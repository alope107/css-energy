// wallportal.js page.html: portals on the sides of blocks the level marks "portal" (levels/rooms.json), PASS/FAIL.
// Takes the first such block with a drawn +z side (BODYINFO plats, drawn) and, from in front of that side:
//   a shot at the side lands there (surface 5, the block's number); a shot at a block without the flag is blocked;
//   a box pressed against the block's back face, right behind the portal, stays on its side (the crossing's band is
//   the wall's thickness, not PDEEP) and isn't drawn in the other portal's window; a box thrown into the portal comes out of portal B; the player walks through.
//   node tools/wallportal.js out/rooms.html
const fs = require('fs'), path = require('path');
const L = require('./lib.js');
const src = process.argv[2];
const info = JSON.parse(fs.readFileSync(src, 'utf8').match(/<!--BODYINFO (.*?)-->/)[1]);
const drawn = new Set((info.drawn || []).map(([k, f]) => `${k}${f}`));
const k = info.plats.findIndex((p, j) => p.portal && drawn.has(`${j}f`) && p.hx >= 60);
const plain = info.plats.findIndex((p, j) => !p.portal && drawn.has(`${j}f`) && p.top - p.bot >= 300 && p.hx >= 60 && p.bot === 0);
if (k < 0) { console.log('no block with "portal" and a +z side: nothing to test'); process.exit(1); }
const pt = info.plats[k], face = pt.z + pt.hz, back = pt.z - pt.hz;
const set = (ini, n, v) => ini.replace(new RegExp(`--${n}:[^;}]*`), `--${n}:${v}`);
let fails = 0;
const report = (ok, name, msg) => { if (!ok) fails++; console.log(`${ok ? 'PASS' : 'FAIL'} ${name}: ${msg}`); };
const r1 = v => Math.round(v * 10) / 10;
async function open(vals) {
  const page = path.join(path.dirname(src), `_wp${process.pid}.html`);
  fs.writeFileSync(page, fs.readFileSync(src, 'utf8').replace(/#INI\{[^}]*\}/, ini => {
    for (const [n, v] of Object.entries(vals)) ini = set(ini, n, v);
    return ini;
  }));
  const t = await L.open(page);
  fs.unlinkSync(page);
  await t.p.waitForTimeout(1500);
  return t;
}
async function shoot(t, P, w) {
  for (let j = 0; j < 4 && (await L.state(t.p, ['WP'])).WP !== (P === 'A' ? 1 : 2); j++) { await L.tap(t, 'Enter'); await t.p.waitForTimeout(250); }
  const n0 = (await L.state(t.p, [`P${P}n`]))[`P${P}n`];
  const [cx, cy] = await L.aim(t, w); await L.click(t, cx, cy); await t.p.waitForTimeout(700);
  const s = await L.state(t.p, [`P${P}s`, `P${P}x`, `P${P}y`, `P${P}z`, `P${P}g`, `P${P}n`]);
  return {landed: s[`P${P}n`] !== n0, s: Math.round(s[`P${P}s`]), g: Math.round(s[`P${P}g`]) - 1, x: s[`P${P}x`], y: s[`P${P}y`], z: s[`P${P}z`]};
}
(async () => {
  const x = pt.x;
  // 1. the shots; box 1 waits behind the wall, pressed against its back face (moving into it), right behind the portal
  let t = await open({ix0: x, iz0: face + 230, iYT: 0, ix1: x, iy1: -25, iz1: back - 27, ivz1: 60, isc1: 0, iqw1: 1, iqx1: 0, iqy1: 0, iqz1: 0});
  if (plain >= 0) {
    const q = info.plats[plain];
    const b = await shoot(t, 'A', [q.x, -150, q.z + q.hz]);
    report(!b.landed, 'plain wall', `a shot at block ${plain}'s side (no "portal"): ${b.landed ? `landed on surface ${b.s}, block ${b.g}` : 'blocked'}`);
  }
  const a = await shoot(t, 'A', [x, -60, face]);
  report(a.landed && a.s === 5 && a.g === k && Math.abs(a.z - face) < 1 && Math.abs(a.y + 80) < 2,
    'portal wall', `a shot at block ${k}'s +z side: ${a.landed ? `surface ${a.s}, block ${a.g}, centre ${r1(a.x)},${r1(-a.y)},${r1(a.z)}` : 'blocked'} (want surface 5, block ${k}, z ${face}, height 80)`);
  // 2. the box behind the wall: still behind it, 1.5 s later
  for (let j = 0; j < 10; j++) { await L.state(t.p, ['Z1']); await t.p.waitForTimeout(150); }
  const b1 = await L.state(t.p, ['X1', 'Y1', 'Z1']);
  report(b1.Z1 < back, 'behind the wall', `box 1 pressed against the back face (z ${back}), behind the portal: ended at ${r1(b1.X1)},${r1(-b1.Y1)},${r1(b1.Z1)}`);
  // ... and isn't drawn in B's window (the view out of A: it's behind A's plane, it would come out in front of B), but
  // is in A's (the view out of B, on the room's wall): gen.py --bk
  const vis = await t.p.evaluate(() => ['A', 'B'].map(P => { const e = document.querySelector(`.cam>.p${P}>.win>.vc>.bodies>.w1`); return e ? getComputedStyle(e).display : 'missing'; }));
  report(vis[1] === 'none' && vis[0] !== 'none', 'hidden behind', `box 1 behind the wall portal A: in A's window ${vis[0]}, in B's ${vis[1]} (want shown, none)`);
  // 3. the player walks into the portal: comes out of B (where the level starts it)
  await t.b.close();
  // (from 70 in front of the portal; walking under load is slow (the engine runs behind real time): up to 10 s)
  t = await open({ix0: x, iz0: face + 70, iYT: 0, iPAs: 5, iPAx: a.x, iPAy: a.y, iPAz: a.z, iPAg: k + 1, iPAd: 2 * pt.hz});
  const B = await L.state(t.p, ['PBx', 'PBy', 'PBz']);
  const ctl = {};
  const walk = L.hold(t, 'ArrowUp', 10000, {ctl});
  let p0;
  for (let j = 0; j < 50; j++) {
    await t.p.waitForTimeout(200);
    p0 = await L.state(t.p, ['X0', 'Y0', 'Z0']);
    if (Math.hypot(p0.X0 - B.PBx, p0.Z0 - B.PBz) < 400) break;
  }
  ctl.stop = true; await walk;
  const dB = Math.hypot(p0.X0 - B.PBx, p0.Z0 - B.PBz);
  report(dB < 400, 'player through',
    `walking into the wall portal: the player ended at ${r1(p0.X0)},${r1(-p0.Y0)},${r1(p0.Z0)}, ${r1(dB)} from portal B (${r1(B.PBx)},${r1(B.PBz)})`);
  await t.b.close();
  // 4. a box thrown into the portal (placed by the level start's shot: open a fresh page, shoot, then throw box 2 at it)
  t = await open({ix0: x + 150, iz0: face + 230, iYT: 0});
  const a2 = await shoot(t, 'A', [x, -60, face]);
  await t.b.close();
  if (!a2.landed) { report(false, 'box through', 'the portal shot was blocked'); }
  else {
    t = await open({ix0: x + 150, iz0: face + 260, iYT: 0, iPAs: 5, iPAx: a2.x, iPAy: a2.y, iPAz: a2.z, iPAg: k + 1, iPAd: 2 * pt.hz,
                    ix2: x, iy2: -60, iz2: face + 120, ivz2: -500, ivx2: 0, ivy2: 0, isc2: 0, iqw2: 1, iqx2: 0, iqy2: 0, iqz2: 0});
    await t.p.waitForTimeout(1500);
    const B2 = await L.state(t.p, ['X2', 'Y2', 'Z2', 'PBx', 'PBz']);
    const d2 = Math.hypot(B2.X2 - B2.PBx, B2.Z2 - B2.PBz);
    report(d2 < 500, 'box through', `box 2 thrown at the wall portal: ended at ${r1(B2.X2)},${r1(-B2.Y2)},${r1(B2.Z2)}, ${r1(d2)} from portal B`);
    await t.b.close();
  }
  console.log(fails ? `${fails} failed` : 'all passed');
  process.exit(fails ? 1 : 0);
})();
