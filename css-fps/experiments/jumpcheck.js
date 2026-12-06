// jumpcheck.js page.html [runs]: smoke.js's "jump" check alone (Space jumps; walking into the step stops at its side;
// walking and Space lands on its top), repeated on fresh pages, PASS/FAIL per run (copied from tools/smoke.js)
const L = require('../tools/lib.js');
const page = process.argv[2];
const ok = (name, cond, msg) => console.log(`${cond ? 'PASS' : 'FAIL'} ${name}: ${msg}`);
const r1 = v => Math.round(v * 10) / 10;
const fresh = async (wait = 1800) => { const t = await L.open(page); await t.p.waitForTimeout(wait); return t; };
(async () => {
 for (let run = 0; run < +(process.argv[3] || 1); run++)
  {
    // Space jumps and lands; walking into the step stops at its side; walking and Space lands on its top
    const t = await fresh();
    const NM = ['X0', 'Y0', 'Z0'];
    let top = 0;
    await L.tap(t, ' ');
    for (let k = 0; k < 25; k++) { top = Math.min(top, (await L.state(t.p, ['Y0'])).Y0); await t.p.waitForTimeout(40); }
    const settle = async () => { let s, n = 0; for (let k = 0; k < 60 && n < 4; k++) { await t.p.waitForTimeout(80); const v = await L.state(t.p, ['VY0', 'Y0']); n = Math.abs(v.VY0) < 1 ? n + 1 : 0; } };
    await settle();
    const s0 = await L.state(t.p, NM);
    const P = t.info.plats[0];
    await L.face(t, [P.x, -40, P.z]);       // walking goes the way the view faces
    // walk (up arrow) until the step's front face stops the player (it slides along it: z stops), then, still walking,
    // jump: it lands on the step's top; then let go. (A keyboard stops the arrow's repeats once Space is pressed: the
    // harness doesn't, so the walk steers the jump all the way.)
    // (stopped: z still for 0.8 s, so a slow page doesn't look stopped between two frames)
    const face = P.z + P.hz + 22;
    const ctl = {}, walk1 = L.hold(t, 'ArrowUp', 30000, {ctl, rate: 10});
    let s1 = await L.state(t.p, NM), since = Date.now();
    for (let k = 0; k < 400; k++) {
      await t.p.waitForTimeout(60); const s = await L.state(t.p, NM);
      if (Math.abs(s.Z0 - s1.Z0) > 0.2) { since = Date.now(); s1 = s; } else if (Date.now() - since > 800) break;
    }
    await L.tap(t, ' ');
    // let go once it stands on the top (or after 12 s)
    for (let k = 0; k < 600; k++) { await t.p.waitForTimeout(20); const v = await L.state(t.p, ['VY0', 'Y0']); if (Math.abs(v.Y0 + P.top + 22) < 3 && Math.abs(v.VY0) < 5) break; }
    ctl.stop = true; await walk1; await settle();
    const s2 = await L.state(t.p, NM);
    const onTop = Math.abs(s2.Y0 + P.top + 22) < 2 && Math.abs(s2.X0 - P.x) < P.hx && Math.abs(s2.Z0 - P.z) < P.hz;
    ok('jump', top < -22 - 90 && Math.abs(s0.Y0 + 22) < 1 && Math.abs(s1.Z0 - face) < 6 && Math.abs(s1.Y0 + 22) < 1 && onTop,
       `Space: up to ${r1(-22 - top)} above the floor, landed at y ${r1(s0.Y0)}; walking into the step stopped at ${r1(s1.X0)}, ${r1(s1.Z0)} (its side + r: z ${face}); walk + Space: at ${[s2.X0, s2.Y0, s2.Z0].map(r1)} (on top: y ${-P.top - 22})`);
    await t.b.close();
  }
})();
