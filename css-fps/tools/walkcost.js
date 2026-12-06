// walkcost.js page.html [ms]: style recalc per pass (median, ms) while the up arrow walks the player, for ab.js:
//   node ../shared/js/ab.js -p walkpass 'node tools/walkcost.js {}' a.html b.html
// (pages from before 2026-11-29 walked with Space too; the arrows walk on all)
// GUN=n: press Enter n times first (the next gun: GUN=1 walks with the rift gun)
const L = require('./lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const t = await L.open(process.argv[2]);
  const ms = +(process.argv[3] || 1500);
  await t.p.waitForTimeout(2500);
  for (let k = 0; k < +(process.env.GUN || 0); k++) { await L.tap(t, 'Enter'); await t.p.waitForTimeout(300); }
  const {events} = await T.record(t.p, {categories: T.CATS.timeline}, () => L.hold(t, 'ArrowUp', ms));
  const st = T.durations(events, 'UpdateLayoutTree');
  console.log(`walkpass ${T.median(st).toFixed(3)} passes ${st.length}`);
  await t.b.close();
})();
