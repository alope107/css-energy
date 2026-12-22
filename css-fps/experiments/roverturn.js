// roverturn.js page.html: screenshots of the rover through a portal while the view turns (out/selfview/turn<k>.png):
// the turret follows the view at once, the chassis eases after it.
const path = require('path');
const L = require('../tools/lib.js');
const [src] = process.argv.slice(2);
(async () => {
  const t = await L.openAt(src, {ix0: 400, iz0: -400, iYT: 0.25, iPAs: 5, iPAx: 400, iPAz: -560, iPBs: 4, iPBx: 560, iPBz: -400},
                           {page: {viewport: {width: 960, height: 540}, deviceScaleFactor: 2}});
  await L.ready(t);
  const A = await L.arena(t);
  await t.p.mouse.move(A.cx, A.cy);
  await t.p.waitForTimeout(1500);
  const shot = async k => { const o = path.join(path.dirname(src), 'selfview', `turn${k}.png`); await t.p.screenshot({path: o, clip: {x: 240, y: 0, width: 480, height: 540}}); console.log(o); };
  await shot(0);
  await t.p.mouse.move(A.left + 3, A.cy);     // turn left (towards the portal ahead)
  await t.p.waitForTimeout(220);
  await t.p.mouse.move(A.cx, A.cy);
  await shot(1);
  await t.p.waitForTimeout(150); await shot(2);
  await t.p.waitForTimeout(800); await shot(3);
  await t.b.close();
})();
