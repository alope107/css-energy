// innerwalls.js [out/playtest.html] [names]: portals on walls inside the room (a pasted level's --portal blocks), pass/fail (~2 min).
// The playtest page (RTB): every block slot is set through #INI (lib.js openAt), so each case builds its own room.
//   both       one portal on each side of a 40-thick wall, face to face: in each window the near portal's own copy is
//              hidden (it lies behind the far portal's plane: it came out in front of the window, its window within, a
//              coarse copy, over the view), and so are the faces behind the far portal
//   walk       the same pair: the player walks into the front portal and comes out behind the wall, and back
//   thin       a 10-thick wall, a portal each side: walked through (no hopping between the two)
//   turn       a portal on a wall running along z (its +x side) and one on the room's back wall: walked through, a 90° turn
//   tunnel     two walls face to face, a portal on each: each window hides its far wall's faces and the room wall behind it
//   box        a box slid (900/s: slower, friction stops it short) into the front portal of the face-to-face pair comes out behind the wall
//   snap       a shot low on a wall standing on the floor snaps down onto the floor; higher up it stays; on a wall
//              that doesn't reach the floor it rests on the wall's bottom edge
//   step       a block standing against a wall's side (a step 60 tall): a portal shot low over it rests on its top
//              (slid out of it, or snapped down from just above), and the player walks out of the other portal onto it
//              (until 2026-12-16 it overlapped the step and the player was sent back and forth between the portals)
//   top        a block standing on another's top: a portal on the top aimed at it slides clear of it
//   narrow     the second portal shot onto the first on a wall too narrow for two side by side lands above it, not blocked
const L = require('./lib.js');
const V = require('../../shared/js/verdict.js')();
const PAGE = process.argv[2] || 'out/playtest.html', ONLY = process.argv[3] ? process.argv[3].split(',') : null;
const r1 = v => Math.round(v * 10) / 10;
const PH = 80;

// every slot: the given blocks ([x0, y0, z0, x1, y1, z1, portal], y up), the rest off
function slots(blocks) {
  const o = {};
  for (let k = 0; k < 10; k++) {
    const b = blocks[k];
    Object.assign(o, {[`iB${k}on`]: b ? 1 : 0, [`iB${k}x0`]: b ? b[0] : -560, [`iB${k}y0`]: b ? b[1] : 0, [`iB${k}z0`]: b ? b[2] : -560,
      [`iB${k}x1`]: b ? b[3] : -480, [`iB${k}y1`]: b ? b[4] : 80, [`iB${k}z1`]: b ? b[5] : -480, [`iB${k}p`]: b ? b[6] : 0});
  }
  return o;
}
// portal P on surface s at (x, y up, z), on block k (-1: the room), depth d
const portal = (P, s, x, y, z, k, d) => ({[`iP${P}s`]: s, [`iP${P}x`]: x, [`iP${P}y`]: -y, [`iP${P}z`]: z, [`iP${P}g`]: k + 1, [`iP${P}d`]: d});
// the bodies out of the way (in a row along the -x wall, asleep), the player where the case puts it
const PARK = Object.fromEntries([1, 2, 3, 4, 5, 6, 7].flatMap(i => [[`ix${i}`, -500], [`iz${i}`, -400 + 100 * i]]));
const WALL = [-360, 0, -80, -80, 440, -40, 1];            // 40 thick, its +z side at z -40, -z side at -80
const FACING = {[-1]: 0, 1: Math.PI};                      // yaw looking -z, +z

async function open(ini) {
  const t = await L.openAt(PAGE, {...PARK, ...ini}, {browser: await S.browser()});
  await L.waitPhys(t, 1.2);
  return t;
}
// walk forward until fn(state) holds (physics-time limit), the key held throughout
async function walkUntil(t, fn, sec = 6) {
  const ctl = {}, walk = L.hold(t, 'ArrowUp', 20000, {ctl});
  const s = await L.until(t, async () => { const s = await L.state(t.p, ['X0', 'Y0', 'Z0']); return fn(s) && s; }, sec);
  ctl.stop = true; await walk;
  return s || await L.state(t.p, ['X0', 'Y0', 'Z0']);
}
// which of the named faces are drawn in P's window (each face name, e.g. pq4b or k6, drawn if any of its copies is)
const drawn = (t, P, names) => t.p.evaluate(([P, names]) => Object.fromEntries(names.map(n => [n,
  [...document.querySelectorAll(`.cam>.p${P}>.win>.vc>.room>.${n}`)].some(x => getComputedStyle(x).display !== 'none') ? 1 : 0])), [P, names]);
const nearCopy = (t, P) => t.p.evaluate(P => { const e = document.querySelector(`.cam>.p${P}>.win>.vc>.p${P}`); return e ? getComputedStyle(e).display : 'missing'; }, P);
async function shoot(t, gun, pt) {
  const P = gun === 1 ? 'A' : 'B', n = [`P${P}s`, `P${P}x`, `P${P}y`, `P${P}z`, `P${P}g`, `P${P}n`];
  await L.gun(t, gun);
  const n0 = (await L.state(t.p, [`P${P}n`]))[`P${P}n`];
  const [x, y] = await L.aim(t, [pt[0], -pt[1], pt[2]]); await L.click(t, x, y); await L.waitPhys(t, 0.5);
  const s = await L.state(t.p, n);
  return {landed: s[`P${P}n`] !== n0, s: Math.round(s[`P${P}s`]), g: Math.round(s[`P${P}g`]) - 1, x: s[`P${P}x`], y: -s[`P${P}y`], z: s[`P${P}z`]};
}
const where = p => p.landed ? `surface ${p.s}, block ${p.g}, centre ${r1(p.x)},${r1(p.y)},${r1(p.z)}` : 'blocked';

const S = L.shared();
const CASES = {
  async both() {
    const t = await open({...slots({4: WALL}), ...portal('A', 5, -220, 80, -40, 4, 40), ...portal('B', 6, -220, 80, -80, 4, 40),
      ix0: -220, iz0: 150, iYT: 0});
    const a = await nearCopy(t, 'A'), b = await nearCopy(t, 'B');
    // A's window looks out of B (the -z side): what's in front of the wall (z > -80) is behind B; B's window the reverse
    const wa = await drawn(t, 'A', ['pq4f', 'k6', 'k5']), wb = await drawn(t, 'B', ['pq4b', 'k5', 'k6']);
    await t.b.close();
    V.ok('both', a === 'none' && b === 'none' && !wa.pq4f && !wa.k6 && wa.k5 && !wb.pq4b && !wb.k5 && wb.k6,
      `near portal's copy in its own window: A ${a}, B ${b} (want none); A's window ${JSON.stringify(wa)}; B's ${JSON.stringify(wb)}`);
  },
  async walk() {
    const ini = {...slots({4: WALL}), ...portal('A', 5, -220, 80, -40, 4, 40), ...portal('B', 6, -220, 80, -80, 4, 40)};
    let t = await open({...ini, ix0: -220, iz0: 60, iYT: FACING[-1]});
    const s1 = await walkUntil(t, s => s.Z0 < -130);
    await t.b.close();
    t = await open({...ini, ix0: -220, iz0: -180, iYT: FACING[1]});
    const s2 = await walkUntil(t, s => s.Z0 > 10);
    await t.b.close();
    V.ok('walk', s1.Z0 < -130 && s2.Z0 > 10, `into A from the front: reached z ${r1(s1.Z0)} (want behind the wall, < -130); into B from behind: z ${r1(s2.Z0)} (want > 10)`);
  },
  async thin() {
    const t = await open({...slots({7: [100, 0, 300, 380, 300, 310, 1]}), ...portal('A', 5, 240, 80, 310, 7, 10), ...portal('B', 6, 240, 80, 300, 7, 10),
      ix0: 240, iz0: 420, iYT: FACING[-1]});
    const s = await walkUntil(t, s => s.Z0 < 200);
    await t.b.close();
    V.ok('thin', s.Z0 < 200, `a 10-thick wall: walked from z 420 into A (z 310), reached z ${r1(s.Z0)} (want through, < 200)`);
  },
  async turn() {
    const t = await open({...slots({6: [-40, 0, -300, 0, 300, 0, 1]}), ...portal('A', 3, 0, 80, -150, 6, 40), ...portal('B', 6, 100, 80, 560, -1, 90),
      ix0: 150, iz0: -150, iYT: 1.5 * Math.PI});
    const s = await walkUntil(t, s => s.Z0 > 300 && s.Z0 < 500);
    await t.b.close();
    V.ok('turn', s.Z0 > 300 && s.Z0 < 500 && Math.abs(s.X0 - 100) < 30,
      `walked -x into A on a wall's +x side: at ${r1(s.X0)},${r1(s.Z0)} (want out of B on the back wall, x ~100, walking -z from 560)`);
  },
  async tunnel() {
    const t = await open({...slots({4: WALL, 5: [-360, 0, 300, -80, 440, 340, 1]}), ...portal('A', 5, -220, 80, -40, 4, 40), ...portal('B', 6, -220, 80, 300, 5, 40),
      ix0: -220, iz0: 150, iYT: FACING[-1]});
    // A's window looks out of B (wall 5's -z side at 300): wall 5 and the back wall are behind it; wall 4 (in front) stays
    const wa = await drawn(t, 'A', ['pq5b', 'pq5f', 'k6', 'pq4f', 'k5']), wb = await drawn(t, 'B', ['pq4f', 'pq4b', 'k5', 'pq5b', 'k6']);
    await t.b.close();
    V.ok('tunnel', !wa.pq5b && !wa.pq5f && !wa.k6 && wa.pq4f && wa.k5 && !wb.pq4f && !wb.pq4b && !wb.k5 && wb.pq5b && wb.k6,
      `A's window ${JSON.stringify(wa)}; B's ${JSON.stringify(wb)}`);
  },
  async box() {
    const t = await open({...slots({4: WALL}), ...portal('A', 5, -220, 80, -40, 4, 40), ...portal('B', 6, -220, 80, -80, 4, 40),
      ix0: 100, iz0: 300, iYT: FACING[-1], ix1: -220, iy1: -25, iz1: 60, ivz1: -900, isc1: 0, iqw1: 1, iqx1: 0, iqy1: 0, iqz1: 0});
    const s = await L.until(t, async () => { const s = await L.state(t.p, ['X1', 'Z1']); return s.Z1 < -130 && s; }, 3) || await L.state(t.p, ['X1', 'Z1']);
    await t.b.close();
    V.ok('box', s.Z1 < -130, `box 1 sent at -900/s (floor friction stops a slower one short) into A from z 60: reached ${r1(s.X1)},${r1(s.Z1)} (want behind the wall, z < -130)`);
  },
  async snap() {
    let t = await open({...slots({4: WALL}), ix0: -220, iz0: 200, iYT: FACING[-1]});
    const lo = await shoot(t, 1, [-220, PH + 30, -40]), hi = await shoot(t, 1, [-220, PH + 48 + 30, -40]);
    await t.b.close();
    t = await open({...slots({8: [0, 100, 300, 300, 440, 340, 1]}), ix0: 150, iz0: 550, iYT: FACING[-1]});
    const fl = await shoot(t, 1, [150, 130, 340]);
    await t.b.close();
    V.ok('snap', lo.landed && Math.abs(lo.y - PH) < 0.5 && hi.landed && hi.y > PH + 48 && fl.landed && Math.abs(fl.y - (100 + PH)) < 0.5,
      `aimed 30 above the lowest: ${where(lo)} (want height ${PH}); 78 above: ${where(hi)} (stays); a wall from 100 up, aimed low: ${where(fl)} (want height ${100 + PH})`);
  },
  async step() {
    const STEP = [-400, 0, -240, -240, 60, -80, 0];
    let t = await open({...slots({4: WALL, 0: STEP}), ix0: -180, iz0: -200, iYT: FACING[1]});
    const over = await shoot(t, 2, [-300, PH + 20, -80]), above = await shoot(t, 2, [-300, 60 + PH + 30, -80]);
    await t.b.close();
    t = await open({...slots({4: WALL, 0: STEP}), ...portal('A', 5, -300, PH, -40, 4, 40), ...portal('B', 6, -300, 60 + PH, -80, 4, 40),
      ix0: -300, iz0: 60, iYT: FACING[-1]});
    const s = await walkUntil(t, s => s.Z0 < -150);
    await t.b.close();
    V.ok('step', Math.abs(over.y - (60 + PH)) < 0.5 && Math.abs(above.y - (60 + PH)) < 0.5 && s.Z0 < -150,
      `a step 60 tall against the wall's -z side: aimed over it ${where(over)}; 30 above it ${where(above)} (want height ${60 + PH}); ` +
      `walked into A: reached ${r1(s.X0)},${r1(-s.Y0)},${r1(s.Z0)} (want out over the step, z < -150)`);
  },
  async top() {
    // a 400 x 400 top 40 up, a 60 block standing on it; A aimed on the top in front of it, within its footprint grown by
    // the portal's half-size (from the far side the ray would meet the small block)
    const t = await open({...slots({2: [-200, 0, -100, 200, 40, 300, 0], 3: [-30, 40, 70, 30, 100, 130, 0]}), ix0: 0, iz0: 420, iYT: FACING[-1]});
    await L.waitPhys(t, 0.5);
    const a = await shoot(t, 1, [0, 40, 180]);
    await t.b.close();
    // clear of the block: its footprint grown by the half-axes (PW along x, PH along z on a top)
    const clear = Math.abs(a.x) >= 30 + 50 - 0.5 || a.z <= 70 - PH + 0.5 || a.z >= 130 + PH - 0.5;
    V.ok('top', a.landed && a.s === 1 && a.g === 2 && clear, `aimed on the top at 0,40,180 in front of a block standing on it (x ±30, z 70..130): ${where(a)} (want clear of it)`);
  },
  async narrow() {
    const t = await open({...slots({4: WALL}), ix0: -220, iz0: 200, iYT: FACING[-1]});
    const a = await shoot(t, 1, [-220, PH, -40]), b = await shoot(t, 2, [-200, PH, -40]);
    await t.b.close();
    const sep = Math.hypot((b.x - a.x) / 50, (b.y - a.y) / PH);
    V.ok('narrow', a.landed && b.landed && b.g === 4 && sep > 2 - 0.01, `A ${where(a)}; B aimed 20 beside it: ${where(b)}, ${r1(sep)} half-axes apart (want ≥ 2)`);
  },
};

(async () => {
  for (const [name, fn] of Object.entries(CASES)) {
    if (ONLY && !ONLY.includes(name)) continue;
    try { await fn(); } catch (e) { V.ok(name, false, `harness error: ${e.message.split('\n')[0]}`); await L.closeAll().catch(() => {}); }
  }
  await S.close();
})().then(V.done, V.crash);
