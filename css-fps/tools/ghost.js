// ghost.js page.html: a body partway through a portal is drawn coming out of the other (harness only). The plank
// (body 5) straddles portal B (back wall), sphere 7 straddles A (left wall), both at the portals' height and asleep
// (so they hang there, as a held body would); the player stands in the room. PASS if:
// the plank's ghost through B shows in the eye's view and in the copy in B's window, the sphere's through A in the
// eye's view and in A's window, the ghost maps the plank's centre to A's side (10 behind A, as it is 10 in front of B),
// the sphere's disc goes through its centre (--dz 0), and no other ghost shows. Screenshots: out/ghost-A.png (facing
// A: the plank coming out of it), out/ghost-B.png (facing B).
const V = require('../../shared/js/verdict.js')();
const L = require('./lib.js');
async function open(src, pos) {
  const [x, z, yaw] = pos;
  const t = await L.openAt(src, {...L.TWO, ix0: x, iz0: z, iYT: yaw, ix5: 260, iy5: -80, iz5: -550, iqw5: 0.707107, iqy5: 0.707107, isc5: 46,
    ix7: -560, iy7: -80, iz7: 40, isc7: 46});
  await t.p.waitForTimeout(2500);
  return t;
}
(async () => {
  const src = process.argv[2];
  let t = await open(src, [-380, 90, -1.35]);
  const r = await t.p.evaluate(() => {
    const shown = [...document.querySelectorAll('.gh')].filter(g => getComputedStyle(g).display !== 'none').map(g => {
      const w = g.closest('.bw,.dw'), pt = g.closest('.vc') && g.closest('.vc').closest('.pt');
      return `${w.classList[1]}${g.classList[1]}@${pt ? pt.classList[1] : 'eye'}`;
    }).sort();
    const gm = document.querySelector('.cam>.bodies>.w5>.gg>.gB>.gm');
    const m = gm && new DOMMatrix(getComputedStyle(gm).transform);
    const disc = document.querySelector('.cam>.discs>.d7>.disc');
    return {shown, shift: m && [m.m41, m.m42, m.m43], dz: getComputedStyle(disc).getPropertyValue('--dz').trim()};
  });
  await t.p.screenshot({path: 'out/ghost-A.png'});
  await t.b.close();
  t = await open(src, [240, -380, 0.15]);
  await t.p.screenshot({path: 'out/ghost-B.png'});
  await t.b.close();
  const want = ['d7gA@eye', 'd7gA@pA', 'w5gB@eye', 'w5gB@pB'];     // (a sphere's ghost is its disc's)
  // the plank's centre (260, -80, -550) maps to (-570, -80, 40): the shift from the wrapper is that minus the centre
  const shiftOk = r.shift && Math.abs(r.shift[0] + 830) < 1 && Math.abs(r.shift[1]) < 1 && Math.abs(r.shift[2] - 590) < 1;
  const ok = JSON.stringify(r.shown) === JSON.stringify(want) && shiftOk && r.dz === '0';
  V.ok('ghost', ok, `shown ${r.shown.join(' ')} (want ${want.join(' ')}); the plank's ghost shifted ${r.shift && r.shift.map(v => v.toFixed(1)).join(',')} (want -830,0,590); the sphere's disc --dz ${r.dz} (want 0)`);
  V.done();
})().catch(V.crash);
