// apart.js page.html: a portal shot onto the other portal lands beside it, not overlapping (pass/fail per case):
//   centre   B aimed at the middle of A (on its wall): pushed along the wall, A unmoved
//   low      B aimed just below A's middle (A touches the floor): the push down meets the floor, so it slides sideways
//   floor    A on the floor, B aimed a little off its middle: pushed straight away from it
//   corner   A and B aimed at the two walls beside a corner: each kept PMARG (gen.py, 2) clear of the other wall (two
//            portals touching in a corner each reach past the other's plane: Chrome's software compositor draws
//            pieces of their windows as nothing)
// Overlap: centres less than 2 apart in half-axes (PW along t, PH along b). Harness only.
const L = require('./lib.js'); L.onFrames();
const PW = 50, PH = 80, PMARG = 2;
const PA = ['PAs', 'PAx', 'PAy', 'PAz', 'PAg'], PB = ['PBs', 'PBx', 'PBy', 'PBz', 'PBg'];
const r1 = v => Math.round(v * 10) / 10;
// the two portals' separation in half-axes, on the same surface (else Infinity)
function sep(s) {
  if (s.PAs !== s.PBs || s.PAg !== s.PBg) return Infinity;
  const wallX = s.PAs === 3 || s.PAs === 4, floor = s.PAs <= 2;
  const du = (wallX ? s.PAz - s.PBz : s.PAx - s.PBx) / PW, dv = (floor ? s.PAz - s.PBz : s.PAy - s.PBy) / PH;
  return Math.hypot(du, dv);
}
const V = require('../../shared/js/verdict.js')(), ok = V.ok;
async function shoot(t, gun, pt) {
  await L.gun(t, gun);
  const [x, y] = await L.aim(t, pt); await L.click(t, x, y); await t.p.waitForTimeout(500);
  return L.state(t.p, [...PA, ...PB]);
}
(async () => {
  for (const kase of ['centre', 'low', 'floor', 'corner']) {
    const t = await L.openAt(process.argv[2], L.TWO);     // (A where the lab had it: the game starts with none)
    await t.p.waitForTimeout(1500);
    if (kase === 'corner') {    // (the lab's room: walls at x, z = +-560; the corner at -560, 560)
      // (30 from the corner: within a portal's half width, so each is pushed to PMARG all the same. At 4 the ray to B
      // now and then met the other wall: a pixel there is about that wide)
      await shoot(t, 1, [-560, -80, 530]);
      const s = await shoot(t, 2, [-530, -80, 560]);
      const za = 560 - (s.PAz + PW), xb = (s.PBx - PW) + 560;
      ok(kase, s.PAs === 3 && s.PBs === 6 && za >= PMARG - 0.01 && xb >= PMARG - 0.01 && za < PMARG + 1 && xb < PMARG + 1,
         `A on ${s.PAs} at ${[s.PAx, s.PAy, s.PAz].map(r1)}, its edge ${r1(za)} from the wall at z 560; B on ${s.PBs} at ${[s.PBx, s.PBy, s.PBz].map(r1)}, ` +
         `its edge ${r1(xb)} from the wall at x -560 (want ${PMARG})`);
      await t.b.close();
      continue;
    }
    let s0 = await L.state(t.p, [...PA, ...PB]);
    if (kase === 'floor') s0 = await shoot(t, 1, [0, 0, 180]);
    const tgt = kase === 'centre' ? [s0.PAx, s0.PAy, s0.PAz] : kase === 'low' ? [s0.PAx, s0.PAy + 30, s0.PAz] : [s0.PAx + 20, 0, s0.PAz + 25];
    const s = await shoot(t, 2, tgt);
    const d = sep(s), still = PA.every(n => Math.abs(s[n] - s0[n]) < 0.01);
    const gap = Math.hypot(s.PBx - tgt[0], s.PBy - tgt[1], s.PBz - tgt[2]);
    ok(kase, s.PBs === s0.PAs && d >= 1.99 && d < 2.2 && still && (kase !== 'low' || Math.abs(s.PBy - s.PAy) < 1),
       `A on ${s.PAs} at ${[s.PAx, s.PAy, s.PAz].map(r1)}${still ? ' (unmoved)' : ' MOVED'}; B aimed at ${tgt.map(r1)}, landed on ${s.PBs} at ${[s.PBx, s.PBy, s.PBz].map(r1)} ` +
       `(${r1(gap)} off the aim); apart ${d.toFixed(2)} half-axes (overlap below 2)`);
    await t.b.close();
  }
  V.done();
})().catch(V.crash);
