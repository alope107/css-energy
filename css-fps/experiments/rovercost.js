// rovercost.js page.html [ms]: style recalc per pass (median, ms) with the player seen through a portal (the free
// corner: a portal ahead, the other on the wall to the right), strafing left and right and turning a little, for ab.js:
//   node ../shared/js/ab.js -p roverpass 'node experiments/rovercost.js {}' a.html b.html
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const t = await L.openAt(process.argv[2], {ix0: 400, iz0: -400, iYT: 0, iPAs: 5, iPAx: 400, iPAz: -560, iPBs: 4, iPBx: 560, iPBz: -400});
  const ms = +(process.argv[3] || 700);
  await L.ready(t);
  const A = await L.arena(t);
  await t.p.mouse.move(A.cx, A.cy);
  await t.p.waitForTimeout(800);
  const {events} = await T.record(t.p, {categories: T.CATS.timeline}, async () => {
    await L.hold(t, 'ArrowLeft', ms); await L.hold(t, 'ArrowRight', ms);
    await t.p.mouse.move(A.left + 3, A.cy); await t.p.waitForTimeout(150); await t.p.mouse.move(A.cx, A.cy); await t.p.waitForTimeout(300);
    await t.p.mouse.move(A.left + A.u * t.info.consts.VW - 3, A.cy); await t.p.waitForTimeout(150); await t.p.mouse.move(A.cx, A.cy); await t.p.waitForTimeout(300);
  });
  // (thread time where the trace has it: other sessions' jobs on the machine inflate wall time)
  const st = events.filter(e => e.ph === 'X' && e.name === 'UpdateLayoutTree').map(e => (e.tdur !== undefined ? e.tdur : e.dur) / 1000);
  console.log(`roverpass ${T.median(st).toFixed(3)} passes ${st.length} thread ${events.some(e => e.tdur !== undefined)}`);
  await t.b.close();
})();
