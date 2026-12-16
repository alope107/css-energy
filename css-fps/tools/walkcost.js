// walkcost.js page.html [ms]: style recalc per pass (median, ms) while the up arrow walks the player, for ab.js:
//   node ../shared/js/ab.js -p walkpass 'node tools/walkcost.js {}' a.html b.html
// (pages from before 2026-11-29 walked with Space too; the arrows walk on all)
// GUN=n: walk with gun n (L.gun: wheel notches; GUN=1 the rift gun); Q=min|lo|med: a quality preset
const L = require('./lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const t = await L.open(process.argv[2]);
  const ms = +(process.argv[3] || 1500);
  if (process.env.Q) await t.p.evaluate(q => { document.getElementById('q' + q).checked = true; }, process.env.Q);     // (Q=min|lo|med: a quality preset)
  await t.p.waitForTimeout(2500);
  await L.gun(t, +(process.env.GUN || 0) % 3);
  const {events} = await T.record(t.p, {categories: T.CATS.timeline}, () => L.hold(t, 'ArrowUp', ms));
  const st = T.durations(events, 'UpdateLayoutTree');
  console.log(`walkpass ${T.median(st).toFixed(3)} passes ${st.length}`);
  await t.b.close();
})();
