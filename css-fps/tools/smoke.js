// smoke.js page.html: the game's behaviours, pass/fail, each in a fresh page (needs a PLAIN=1 build: BODYINFO)
//   settle    the stack falls asleep, every register reads a number
//   walk      up arrow held 1 s (with a keyboard's repeat delay) walks without a pause and stops; right arrow strafes
//   space     Space held walks exactly while held; Space + left walks diagonally
//   guns      the wheel: down, down, down, up steps the guns 2, 3, 1, 3; from a bar tile it steps on from that gun;
//             Enter picks the next gun; Space's release and clicks (they click the button too) don't
//   jump      Space tapped twice jumps ~105 up and lands; one press doesn't; walking into the step stops at its side;
//             walking and a double tap lands on its top
//   box-jump  a box dropped from the tractor (the wheel's gun change drops it): jump onto it, and jump again from it
//   look      the pointer's offset turns the look; the edge band keeps turning; the middle stops
//   tractor   aimed at a box, a click holds it in front of the eye; the next click launches it
//   rift      with the second gun a click on the floor ahead puts portal A there
//   throw     a box launched into portal B comes out of portal A
//   fall-in   a portal opened under the sleeping stack: it wakes, falls in and comes out of B
//   through   the player walks into a floor portal and comes out of the wall portal facing the room
//   reset     the reset button puts the room back
// Real time, one check after another: run nothing else beside it (../shared/README.md#parallel-runs).
const L = require('./lib.js');
const page = process.argv[2];
let fails = 0;
const ok = (name, cond, msg) => { console.log(`${cond ? 'PASS' : 'FAIL'} ${name}: ${msg}`); if (!cond) fails++; };
const r1 = v => Math.round(v * 10) / 10;
// the physics' speed against real time, at most: two steps of 1/90 s per frame, so a page under 45 fps (a loaded
// machine) runs slow (uneven frames give fewer steps still); the walking checks scale their distances by it (from a
// per-frame log's frame rate) and allow down to 70% of that
const rate = log => Math.min(1, 2 * (log.length - 1) / ((log[log.length - 1][0] - log[0][0]) / 1000) / 90);
const fresh = async (wait = 1800) => { const t = await L.open(page); await t.p.waitForTimeout(wait); return t; };

(async () => {
  const c = (await L.open(page).then(async t => { const i = t.info; await t.b.close(); return i; })).consts;
  {
    const t = await fresh(3000);
    const regs = t.info.regs;
    const s = await L.state(t.p, regs);
    const bad = regs.filter(n => !Number.isFinite(s[n]));
    ok('settle', bad.length === 0 && s.SC3 > 45.5 && Math.abs(s.Y3 + 125) < 3,
       `${bad.length} registers not numbers${bad.length ? ' (' + bad.slice(0, 5) + ')' : ''}; top box y ${r1(s.Y3)}, sleep counter ${r1(s.SC3)}`);
    await t.b.close();
  }
  {
    // the arrow keys as a keyboard sends them (one keydown, 500 ms repeat delay, repeats): no pause, and they stop
    const t = await fresh();
    const NM = ['Z0', 'X0', 'yt'];
    const s0 = await L.state(t.p, NM);
    await L.startLog(t.p);
    await L.hold(t, 'ArrowUp', 1000);
    await t.p.waitForTimeout(400);
    const log = await L.stopLog(t.p);
    const s1 = await L.state(t.p, NM);
    // the longest stretch of frames without motion between the first motion and the key's release (~1000 ms)
    let gap = 0, last = null;
    for (let k = 1; k < log.length; k++) {
      if (Math.abs(log[k][2] - log[k - 1][2]) > 0.05) { if (last !== null) gap = Math.max(gap, log[k][0] - last); last = log[k][0]; }
      if (log[k][0] > 1000) break;
    }
    const tail = log.filter(r => r[0] > 1000).reduce((m, r, k, a) => k && Math.abs(r[2] - a[k - 1][2]) > 0.05 ? r[0] : m, 1000);
    await L.hold(t, 'ArrowRight', 1000); await t.p.waitForTimeout(400);
    const s2 = await L.state(t.p, NM);
    const k = rate(log);
    ok('walk', s0.Z0 - s1.Z0 > 180 * Math.min(1, 0.7 * k / 0.9) && Math.abs(s1.X0 - s0.X0) < 5 && gap < 120 && tail < 1450 && s2.X0 - s1.X0 > 150 * Math.min(1, 0.7 * k / 0.9) && Math.abs(s2.Z0 - s1.Z0) < 5,
       `forward ${r1(s0.Z0 - s1.Z0)} (sideways ${r1(s1.X0 - s0.X0)}), longest pause while held ${gap} ms, last motion ${tail} ms (key up ~1000); right arrow strafed ${r1(s2.X0 - s1.X0)} (forward ${r1(s1.Z0 - s2.Z0)}); physics at up to ${r1(k * 100)}% of real time`);
    await t.b.close();
  }
  {
    // Space held on the focused page: walks exactly while held; with an arrow pressed after it, walks diagonally
    const t = await fresh();
    const NM = ['Z0', 'X0', 'yt'];
    const s0 = await L.state(t.p, NM);
    await L.startLog(t.p);
    const h0 = Date.now(); await L.hold(t, ' ', 1000); const held = Date.now() - h0;     // (the keyup's real time)
    await t.p.waitForTimeout(400);
    const log = await L.stopLog(t.p);
    const s1 = await L.state(t.p, NM);
    const lastMove = log.reduce((m, r, k, a) => k && Math.abs(r[2] - a[k - 1][2]) > 0.05 ? r[0] : m, 0);
    const frame = (log[log.length - 1][0] - log[0][0]) / (log.length - 1);     // ms per frame: the stop is seen a frame or two late
    await Promise.all([L.hold(t, ' ', 1500), t.p.waitForTimeout(150).then(() => L.hold(t, 'ArrowLeft', 1200))]);
    await t.p.waitForTimeout(300);
    const s2 = await L.state(t.p, NM);
    const k = rate(log);
    ok('space', s0.Z0 - s1.Z0 > 260 * k * (k > 0.97 ? 0.8 : 0.7) && s0.Z0 - s1.Z0 < 260 * k + 40 && lastMove < held + 100 + 2 * frame && s1.Z0 - s2.Z0 > 120 * 0.7 * k && s1.X0 - s2.X0 > 100 * 0.7 * k,
       `1 s of Space walked ${r1(s0.Z0 - s1.Z0)} (want ~${r1(260 * k)}: physics at up to ${r1(k * 100)}% of real time), last motion ${lastMove} ms (key up at ${held}); Space + left moved ${r1(s1.Z0 - s2.Z0)} forward and ${r1(s1.X0 - s2.X0)} left`);
    await t.b.close();
  }
  {
    // the gun wheel steps the guns; a bar tile picks one and the wheel steps on from it; Space's release and clicks
    // click the page's button like Enter, and mustn't jump
    const t = await fresh();
    const wp = [];
    const gun = async () => wp.push((await L.state(t.p, ['WP'])).WP);
    for (const dy of [100, 100, 100, -100]) { await L.wheel(t, dy); await gun(); }
    await L.press(t, '.gr .q1'); await t.p.waitForTimeout(200); await L.wheel(t, 100); await gun();
    for (let k = 0; k < 2; k++) { await L.tap(t, 'Enter'); await t.p.waitForTimeout(200); await gun(); }
    await L.hold(t, ' ', 300); await t.p.waitForTimeout(300); await gun();
    const A = await L.arena(t); await L.click(t, A.cx, A.cy); await t.p.waitForTimeout(300); await gun();
    ok('guns', wp.join() === '1,2,0,2,2,0,1,1,1', `the wheel picked guns ${wp.slice(0, 4)}; from bar tile 2, the wheel picked ${wp[4]}; Enter, Enter: ${wp.slice(5, 7)}; after Space and a click: ${wp.slice(7)} (unchanged)`);
    await t.b.close();
  }
  {
    // Space tapped twice jumps and lands, one press doesn't; walking into the step stops at its side; walking and a
    // double tap lands on its top
    const t = await fresh();
    const NM = ['X0', 'Y0', 'Z0'];
    let top = 0, top1 = 0;
    await L.tap(t, ' ');
    for (let k = 0; k < 15; k++) { top1 = Math.min(top1, (await L.state(t.p, ['Y0'])).Y0); await t.p.waitForTimeout(40); }
    await t.p.waitForTimeout(300);
    await L.dtap(t);
    for (let k = 0; k < 25; k++) { top = Math.min(top, (await L.state(t.p, ['Y0'])).Y0); await t.p.waitForTimeout(40); }
    const settle = async () => { let s, n = 0; for (let k = 0; k < 60 && n < 4; k++) { await t.p.waitForTimeout(80); const v = await L.state(t.p, ['VY0', 'Y0']); n = Math.abs(v.VY0) < 1 ? n + 1 : 0; } };
    await settle();
    const s0 = await L.state(t.p, NM);
    const P = t.info.plats[0];
    const [x, y] = await L.aim(t, [P.x, -40, P.z]);
    await t.p.mouse.move(x, y); await t.p.waitForTimeout(300);
    // walk (Space) until the step's front face stops the player (it slides along it: z stops), then, still walking,
    // jump: it lands on the step's top; then let go
    const ctl = {}, walk1 = L.hold(t, ' ', 12000, {ctl});
    let s1 = await L.state(t.p, NM), still = 0;
    for (let k = 0; k < 120 && still < 3; k++) { await t.p.waitForTimeout(80); const s = await L.state(t.p, NM); still = Math.abs(s.Z0 - s1.Z0) < 0.2 ? still + 1 : 0; s1 = s; }
    const face = P.z + P.hz + 22;
    ctl.stop = true; await walk1; await t.p.waitForTimeout(80);   // let go and press again (a double tap), held on
    const ctl2 = {}, walk2 = L.hold(t, ' ', 5000, {ctl: ctl2, delay: 0});
    // let go once it stands on the top (or after 2.4 s)
    for (let k = 0; k < 120; k++) { await t.p.waitForTimeout(20); const v = await L.state(t.p, ['VY0', 'Y0']); if (Math.abs(v.Y0 + P.top + 22) < 3 && Math.abs(v.VY0) < 5) break; }
    ctl2.stop = true; await walk2; await settle();
    const s2 = await L.state(t.p, NM);
    const onTop = Math.abs(s2.Y0 + P.top + 22) < 2 && Math.abs(s2.X0 - P.x) < P.hx && Math.abs(s2.Z0 - P.z) < P.hz;
    ok('jump', top1 > -24 && top < -22 - 90 && Math.abs(s0.Y0 + 22) < 1 && Math.abs(s1.Z0 - face) < 6 && Math.abs(s1.Y0 + 22) < 1 && onTop,
       `one Space press rose ${r1(-22 - top1)}; a double tap: up to ${r1(-22 - top)} above the floor, landed at y ${r1(s0.Y0)}; walking into the step stopped at ${r1(s1.X0)}, ${r1(s1.Z0)} (its side + r: z ${face}); walk + double tap: at ${[s2.X0, s2.Y0, s2.Z0].map(r1)} (on top: y ${-P.top - 22})`);
    await t.b.close();
  }
  {
    // a box carried with the tractor and dropped (a gun change drops it); jump onto it from beside it, and from it
    const t = await fresh();
    const NM = ['X0', 'Y0', 'Z0', 'VY0', 'X6', 'Y6', 'Z6'];
    const st = () => L.state(t.p, NM);
    let s = await st();
    let [x, y] = await L.aim(t, [s.X6, s.Y6, s.Z6]);
    await L.click(t, x, y); await t.p.waitForTimeout(1000);
    const A = await L.arena(t);
    await t.p.mouse.move(x, A.cy); await t.p.waitForTimeout(600);     // a level look: the box hangs ahead at eye height
    await L.wheel(t, 100, {stay: true}); await t.p.waitForTimeout(600); await L.wheel(t, -100, {stay: true}); await t.p.waitForTimeout(300);
    s = await st();
    [x, y] = await L.aim(t, [s.X6, -40, s.Z6]); await t.p.mouse.move(x, y); await t.p.waitForTimeout(300);
    let ctl = {}, walk = L.hold(t, ' ', 5000, {ctl});
    for (let k = 0; k < 150; k++) { await t.p.waitForTimeout(30); const v = await st(); if (Math.hypot(v.X6 - v.X0, v.Z6 - v.Z0) < 95) break; }
    ctl.stop = true; await walk; await t.p.waitForTimeout(400);
    s = await st(); [x, y] = await L.aim(t, [s.X6, -40, s.Z6]); await t.p.mouse.move(x, y); await t.p.waitForTimeout(300);   // straight at it
    await L.dtap(t, 200);     // jump (a double tap), and drift toward the box in the air (the second press held)
    let up = false;
    let fell = false;
    for (let k = 0; k < 60; k++) { await t.p.waitForTimeout(40); const v = await st(); if (v.Y0 < -40) up = true; if (up && v.VY0 > 50) fell = true; if (fell && Math.abs(v.VY0) < 1) break; }
    await t.p.waitForTimeout(500);
    for (let k = 0, n = 0; k < 40 && n < 4; k++) { await t.p.waitForTimeout(50); n = Math.abs((await st()).VY0) < 1 ? n + 1 : 0; }   // at rest
    const s1 = await st();
    let top = s1.Y0;
    // (a double tap's first press walks a little: face the box's centre, so it walks onto the box, not off it)
    if (Math.hypot(s1.X6 - s1.X0, s1.Z6 - s1.Z0) > 3) await L.face(t, [s1.X6, s1.Y0 - t.info.consts.EYE, s1.Z6]);
    await L.tap(t, ' ', 70); await t.p.waitForTimeout(80); await L.hold(t, ' ', 80, {delay: 80});
    for (let k = 0; k < 25; k++) { await t.p.waitForTimeout(40); top = Math.min(top, (await st()).Y0); }
    const onBox = Math.abs(s1.Y0 - (s1.Y6 - 30 - 22)) < 3;
    ok('box-jump', onBox && s1.Y0 - top > 90, `standing at y ${r1(s1.Y0)} on the box (its top + r: ${r1(s1.Y6 - 52)}); jumped ${r1(s1.Y0 - top)} up from it`);
    await t.b.close();
  }
  {
    // the mouse: the pointer's offset turns the look at once; in the edge band the view keeps turning, back in the middle it stops
    const t = await fresh();
    const A = await L.arena(t);
    await t.p.mouse.move(A.cx + 200 * A.u, A.cy); await t.p.waitForTimeout(300);
    const l1 = await L.look(t);
    await t.p.mouse.move(A.cx + 440 * A.u, A.cy); await t.p.waitForTimeout(1000);
    const l2 = await L.look(t);
    await t.p.mouse.move(A.cx, A.cy); await t.p.waitForTimeout(300);
    const l3 = await L.look(t);
    await t.p.waitForTimeout(500);
    const l4 = await L.look(t);
    const spun = l3.yt - l1.yt;
    ok('look', Math.abs(l1.yaw - l1.yt - 0.51) < 0.05 && spun > 0.8 && spun < 3 && Math.abs(l4.yt - l3.yt) < 0.02 && Math.abs(l3.yaw - l3.yt) < 0.02,
       `pointer 200 px right: looking ${r1(l1.yaw - l1.yt)} rad right; 1 s in the edge band turned ${r1(spun)} rad; back in the middle ${r1(l4.yt - l3.yt)} rad in 0.5 s`);
    await t.b.close();
  }
  {
    const t = await fresh();
    const NM = ['X3', 'Y3', 'Z3', 'VX3', 'VY3', 'VZ3', 'GI', 'X0', 'Y0', 'Z0'];
    let s = await L.state(t.p, NM);
    const [x, y] = await L.aim(t, [s.X3, s.Y3, s.Z3]);
    await L.click(t, x, y);
    await t.p.waitForTimeout(900);
    s = await L.state(t.p, NM);
    const d = Math.hypot(s.X3 - s.X0, s.Y3 - (s.Y0 - c.EYE), s.Z3 - s.Z0);
    const R = Math.hypot(25, 25, 25);
    const held = s.GI === 4 && Math.abs(d - (R + 110)) < 40;
    const A = await L.arena(t);
    await L.click(t, x, y - 80 * A.u);     // launched over the rest of the stack
    await t.p.waitForTimeout(60);
    const s2 = await L.state(t.p, NM);
    const v = Math.hypot(s2.VX3, s2.VY3, s2.VZ3);
    ok('tractor', held && s2.GI === 0 && v > 600, `held ${s.GI} at ${r1(d)} from the eye (want ${r1(R + 110)}); after the second click held ${s2.GI}, speed ${r1(v)}`);
    await t.b.close();
  }
  {
    const t = await fresh();
    await L.wheel(t, 100);
    const w = await L.state(t.p, ['WP']);
    const [x, y] = await L.aim(t, [0, 0, 200]);
    await L.click(t, x, y);
    await t.p.waitForTimeout(300);
    const s = await L.state(t.p, ['PAs', 'PAx', 'PAy', 'PAz', 'PBs']);
    ok('rift', w.WP === 1 && s.PAs === 1 && Math.abs(s.PAy) < 0.5 && s.PAz > 0 && s.PAz < 380 && s.PBs === 5,
       `weapon ${w.WP}; portal A on surface ${s.PAs} at ${[s.PAx, s.PAy, s.PAz].map(r1)}; B still on ${s.PBs}`);
    await t.b.close();
  }
  {
    const t = await fresh();
    const NM = ['X4', 'Y4', 'Z4', 'GI', 'PBx', 'PBy', 'PBz', 'PAx'];
    let s = await L.state(t.p, NM);
    let [x, y] = await L.aim(t, [s.X4, s.Y4, s.Z4]);
    await L.click(t, x, y);
    await t.p.waitForTimeout(900);
    [x, y] = await L.aim(t, [s.PBx, s.PBy, s.PBz]);
    await t.p.mouse.move(x, y); await t.p.waitForTimeout(400);
    await L.click(t, x, y);
    let out = null;
    for (let k = 0; k < 40 && !out; k++) {
      s = await L.state(t.p, NM);
      if (s.X4 < s.PAx + 100) out = s;
      await t.p.waitForTimeout(40);
    }
    ok('throw', !!out, out ? `box 4 came out of portal A at ${[out.X4, out.Y4, out.Z4].map(r1)}` : `box 4 never came out of A (last at ${[s.X4, s.Y4, s.Z4].map(r1)})`);
    await t.b.close();
  }
  {
    // a portal opened under the sleeping stack: the shot wakes it, it falls in and comes out of B
    const t = await fresh(2500);
    const s0 = await L.state(t.p, ['SC1', 'Y1', 'PBz']);
    await L.press(t, '.gr .q1'); await t.p.waitForTimeout(200);
    const [x, y] = await L.aim(t, [-60, 0, -120]);
    await L.click(t, x, y);
    let out = null;
    for (let k = 0; k < 50 && !out; k++) {
      const s = await L.state(t.p, ['X1', 'Y1', 'Z1', 'PAs']);
      if (s.Z1 > s0.PBz && s.Z1 < s0.PBz + 200 && s.X1 > 100) out = s;
      await t.p.waitForTimeout(40);
    }
    ok('fall-in', s0.SC1 > 45.5 && !!out, out ? `the stack's bottom box (asleep: ${r1(s0.SC1)}) fell through A and came out of B at ${[out.X1, out.Y1, out.Z1].map(r1)}` : `box 1 never came out of B (asleep at the start: ${r1(s0.SC1)})`);
    await t.b.close();
  }
  {
    const t = await fresh();
    await L.press(t, '.gr .q1'); await t.p.waitForTimeout(200);
    const [x, y] = await L.aim(t, [0, 0, 180]);
    await L.click(t, x, y);
    await t.p.waitForTimeout(300);
    const a = await L.state(t.p, ['PAs', 'PAz', 'PBx', 'PBz']);
    const A = await L.arena(t);
    await t.p.mouse.move(A.cx, A.cy);      // look straight ahead, so walking goes straight
    const walk = L.hold(t, 'ArrowUp', 3000);
    let out = null;
    const t0 = Date.now();
    while (Date.now() - t0 < 6000 && !out) {
      const s = await L.state(t.p, ['X0', 'Y0', 'Z0', 'yt']);
      if (Math.abs(s.X0 - a.PBx) < 30 && s.Z0 < 0) out = s;   // (out of B: x jumps to B's)
      await t.p.waitForTimeout(30);
    }
    await walk;
    ok('through', a.PAs === 1 && !!out && Math.abs(((out.yt % 6.2832) + 6.2832) % 6.2832 - Math.PI) < 0.05,
       out ? `portal A on the floor at z ${r1(a.PAz)}; the player came out at ${[out.X0, out.Y0, out.Z0].map(r1)}, facing ${r1(out.yt)} rad` : 'the player never came out of B');
    await t.b.close();
  }
  {
    const t = await fresh();
    const s0 = await L.state(t.p, ['Z0', 'Y3', 'PAs']);
    await L.hold(t, 'ArrowUp', 600);
    await L.press(t, '.gr .q1'); await t.p.waitForTimeout(200);
    const [x, y] = await L.aim(t, [0, 0, 100]);
    await L.click(t, x, y); await t.p.waitForTimeout(300);
    const s1 = await L.state(t.p, ['Z0', 'PAs']);
    await L.press(t, '.gr .qr', 200); await t.p.waitForTimeout(400);
    const s2 = await L.state(t.p, ['Z0', 'Y3', 'PAs']);
    ok('reset', s1.Z0 < s0.Z0 - 30 && s1.PAs === 1 && Math.abs(s2.Z0 - s0.Z0) < 1 && s2.PAs === s0.PAs,
       `player z ${r1(s0.Z0)} -> ${r1(s1.Z0)} -> ${r1(s2.Z0)}; portal A surface ${s0.PAs} -> ${s1.PAs} -> ${s2.PAs}`);
    await t.b.close();
  }
  console.log(fails ? `${fails} failed` : 'all passed');
  process.exit(fails ? 1 : 0);
})();
