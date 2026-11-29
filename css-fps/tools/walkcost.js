// walkcost.js page.html [ms]: style recalc per pass (median, ms) while Space walks the player, for ab.js:
//   node ../shared/js/ab.js -p walkpass 'node tools/walkcost.js {}' a.html b.html
// (Space walks on every version of the page, so it compares builds with different keyboards)
const L = require('./lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const t = await L.open(process.argv[2]);
  const ms = +(process.argv[3] || 1500);
  await t.p.waitForTimeout(2500);
  const {events} = await T.record(t.p, {categories: T.CATS.timeline}, () => L.hold(t, ' ', ms));
  const st = T.durations(events, 'UpdateLayoutTree');
  console.log(`walkpass ${T.median(st).toFixed(3)} passes ${st.length}`);
  await t.b.close();
})();
