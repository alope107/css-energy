// touchidle.js page.html: style per pass and per frame with the page idle on a touch screen (touch.js's phone viewport),
// no finger down (the follower and the pads' registers are written every pass there)
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const t = await L.open(process.argv[2], {page: {viewport: {width: 844, height: 390}, hasTouch: true, isMobile: true, deviceScaleFactor: 1}});
  await t.p.waitForTimeout(3000);
  const ms = 1500;
  const {events, result} = await T.record(t.p, {categories: T.CATS.timeline}, () => t.p.evaluate(ms => new Promise(r => { let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 < ms) requestAnimationFrame(f); else r(n / ms * 1000); }; requestAnimationFrame(f); }), ms));
  const st = T.durations(events, 'UpdateLayoutTree');
  const tm = await t.p.evaluate(() => getComputedStyle(document.getElementById('app')).getPropertyValue('--tm'));
  console.log(`touchidle tm ${tm} rAF ${result.toFixed(0)} fps, ${st.length} passes, median ${T.median(st).toFixed(2)} ms, frame ${(st.reduce((a, b) => a + b, 0) / ms * 1000 / result).toFixed(2)} ms`);
  await t.b.close();
})();
