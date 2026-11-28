// screenshots with the pointer at a few places, and the style cost of mouse moves (harness only)
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const t = await L.open(process.argv[2]);
  await t.p.waitForTimeout(2500);
  const A = await L.arena(t);
  for (const [n, dx, dy] of [['centre', 0, 0], ['right', 250, 0], ['up', -100, -180], ['bar', -40, 238]]) {
    await t.p.mouse.move(A.cx + dx * A.u, A.cy + dy * A.u); await t.p.waitForTimeout(300);
    await t.p.screenshot({path: `out/mouse-${n}.png`});
  }
  // sweep the mouse back and forth for 1.5 s (inside the absolute range: no spin)
  const {events} = await T.record(t.p, {categories: T.CATS.timeline}, async () => {
    for (let k = 0; k < 90; k++) { await t.p.mouse.move(A.cx + 300 * Math.sin(k / 8) * A.u, A.cy + 100 * Math.cos(k / 11) * A.u); await t.p.waitForTimeout(16); }
  });
  const st = T.durations(events, 'UpdateLayoutTree'), ly = T.durations(events, 'Layout');
  console.log(`mouse sweep: ${st.length} style passes, median ${T.median(st).toFixed(2)} ms, total ${st.reduce((a, b) => a + b, 0).toFixed(0)} ms; layout total ${ly.reduce((a, b) => a + b, 0).toFixed(0)} ms`);
  await t.b.close();
})();
