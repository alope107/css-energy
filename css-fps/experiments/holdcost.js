// holdcost.js page.html: style recalc per pass (median, ms) while the tractor holds box 4 and the aim sweeps it about,
// for ab.js (harness only).   node ../shared/js/ab.js -r 10 -p holdpass 'node experiments/holdcost.js {}' a.html b.html
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const t = await L.open(process.argv[2], {viewport: {width: 1280, height: 720}});
  await t.p.waitForTimeout(2000);
  const s = await L.state(t.p, ['X4', 'Y4', 'Z4']);
  const [x, y] = await L.aim(t, [s.X4, s.Y4, s.Z4]);
  await L.click(t, x, y);
  await t.p.waitForTimeout(500);
  const A = await L.arena(t);
  const {events} = await T.record(t.p, {categories: T.CATS.timeline}, async () => {
    for (let k = 0; k < 60; k++) {     // inside the dead zone: the view stays, the held box follows the aim
      await t.p.mouse.move(A.cx + 70 * Math.sin(k / 6) * A.u, A.cy + 40 * Math.cos(k / 9) * A.u);
      await t.p.waitForTimeout(30);
    }
  });
  const held = (await L.state(t.p, ['GI'])).GI;
  const st = T.durations(events, 'UpdateLayoutTree');
  console.log(`holdpass ${T.median(st).toFixed(3)} passes ${st.length} held ${held.toFixed(0)}`);
  await t.b.close();
})();
