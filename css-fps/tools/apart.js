// apart.js page.html: a portal shot onto the other portal lands beside it, not overlapping (pass/fail per case):
//   centre   B aimed at the middle of A (on its wall): pushed along the wall, A unmoved
//   low      B aimed just below A's middle (A touches the floor): the push down meets the floor, so it slides sideways
//   floor    A on the floor, B aimed a little off its middle: pushed straight away from it
// Overlap: centres less than 2 apart in half-axes (PW along t, PH along b). Harness only.
const L = require('./lib.js');
const PW = 50, PH = 80;
const PA = ['PAs', 'PAx', 'PAy', 'PAz', 'PAg'], PB = ['PBs', 'PBx', 'PBy', 'PBz', 'PBg'];
const r1 = v => Math.round(v * 10) / 10;
// the two portals' separation in half-axes, on the same surface (else Infinity)
function sep(s) {
  if (s.PAs !== s.PBs || s.PAg !== s.PBg) return Infinity;
  const wallX = s.PAs === 3 || s.PAs === 4, floor = s.PAs <= 2;
  const du = (wallX ? s.PAz - s.PBz : s.PAx - s.PBx) / PW, dv = (floor ? s.PAz - s.PBz : s.PAy - s.PBy) / PH;
  return Math.hypot(du, dv);
}
let fails = 0;
const ok = (name, pass, msg) => { if (!pass) fails++; console.log(`${pass ? 'PASS' : 'FAIL'} ${name}: ${msg}`); };
async function shoot(t, gun, pt) {
  for (let k = 0; k < 4 && (await L.state(t.p, ['WP'])).WP !== gun; k++) { await L.tap(t, 'Enter'); await t.p.waitForTimeout(200); }
  const [x, y] = await L.aim(t, pt); await L.click(t, x, y); await t.p.waitForTimeout(500);
  return L.state(t.p, [...PA, ...PB]);
}
(async () => {
  for (const kase of ['centre', 'low', 'floor']) {
    const t = await L.open(process.argv[2]);
    await t.p.waitForTimeout(1500);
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
  console.log(fails ? `${fails} failed` : 'all passed');
  process.exit(fails ? 1 : 0);
})();
