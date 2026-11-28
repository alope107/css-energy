// node tools/touch.js out/riftlab.html: the touch controls on a phone held sideways (pass/fail, exit 1 on a failure).
// Real gestures: CDP touch events on a touch-emulated mobile viewport go through Chromium's gesture recognizer (touch
// slop, scroll latching, show-press, taps), as on a phone. One finger at a time (ARCHITECTURE.md §2 "Touch").
//   mode     a coarse pointer: --tm 1, the sticks shown, no crosshair
//   walk     the left stick pushed up and held: the player walks forward; let go: it stops (the stick snaps back)
//   strafe   the left stick pushed right: the player moves to its right
//   turn     the right stick pushed right: the view turns right while held, and stops when let go
//   pitch    the right stick pushed up: the view looks up while held
//   jump     a tap on the right stick: the player jumps (and a drag on it doesn't)
//   tools    a tap on the top bar's tiles picks the gun
//   portal   a tap on a wall opens the portal where it was tapped (three places); one on a platform doesn't
//   tractor  a tap on a body picks it up, a tap elsewhere launches it
const L = require('./lib.js');
const PAGE = {viewport: {width: 915, height: 412}, deviceScaleFactor: 2.625, isMobile: true, hasTouch: true};
(async () => {
  const fails = []; const note = (ok, msg) => { console.log((ok ? 'ok   ' : 'FAIL ') + msg); if (!ok) fails.push(msg); };
  const t = await L.open(process.argv[2] || 'out/riftlab.html', {page: PAGE});
  const {p, cdp, info} = t; const c = info.consts;
  const T = (type, pts) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: pts.map(([x, y], i) => ({x, y, id: i}))});
  const ctr = sel => p.evaluate(s => { const b = document.querySelector(s).getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }, sel);
  const st = n => L.state(p, n);
  // a drag from (x, y) by (dx, dy) over 8 moves, held for ms, then lifted
  const drag = async ([x, y], dx, dy, ms, during) => {
    await T('touchStart', [[x, y]]);
    for (let k = 1; k <= 8; k++) { await T('touchMove', [[x + dx * k / 8, y + dy * k / 8]]); await p.waitForTimeout(16); }
    const a = await during(); await p.waitForTimeout(ms); const b = await during();
    await T('touchEnd', []); return [a, b];
  };
  const tap = async ([x, y]) => { await T('touchStart', [[x, y]]); await p.waitForTimeout(50); await T('touchEnd', []); };
  const settle = async () => { for (let k = 0; k < 30; k++) { const a = await st(['X0', 'Y0', 'Z0']); await p.waitForTimeout(150); const b = await st(['X0', 'Y0', 'Z0']);
    if (Math.hypot(a.X0 - b.X0, a.Y0 - b.Y0, a.Z0 - b.Z0) < 0.5) return; } };
  // world point -> page px in touch mode (yaw = yt, pitch PITCH: the right stick at rest)
  const project = async pt => {
    const s = await st(['X0', 'Y0', 'Z0', 'yt']); const A = await L.arena(t);
    const r = [pt[0] - s.X0, pt[1] - (s.Y0 - c.EYE), pt[2] - s.Z0];
    const yaw = s.yt, pitch = c.PITCH * Math.PI / 180, cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    const x1 = r[0] * cy + r[2] * sy, z1 = -r[0] * sy + r[2] * cy, y2 = r[1] * cp - z1 * sp, z2 = r[1] * sp + z1 * cp;
    return [A.cx + x1 * c.PERSP / -z2 * A.u, A.cy + y2 * c.PERSP / -z2 * A.u, z2 < 0];
  };
  await p.waitForTimeout(1500); await settle();
  const L0 = await ctr('.sL'), R0 = await ctr('.sR');

  { const m = await p.evaluate(() => [getComputedStyle(document.getElementById('app')).getPropertyValue('--tm').trim(),
      getComputedStyle(document.querySelector('.sL')).display, getComputedStyle(document.querySelector('.xh')).display]);
    note(m[0] === '1' && m[1] === 'block' && m[2] === 'none', `mode: --tm ${m[0]}, sticks ${m[1]}, crosshair ${m[2]}`); }

  // walk and strafe: displacement along the facing (yaw yt: forward (sin, -cos), right (cos, sin))
  for (const [name, dx, dy, fw, rt] of [['walk', 0, -45, 1, 0], ['strafe', 45, 0, 0, 1]]) {
    const s0 = await st(['X0', 'Z0', 'yt']);
    const [a, b] = await drag(L0, dx, dy, 1000, () => st(['X0', 'Z0']));
    await p.waitForTimeout(700); const s2 = await st(['X0', 'Z0']); await p.waitForTimeout(300); const s3 = await st(['X0', 'Z0']);
    const f = (q, r) => [(r.X0 - q.X0) * Math.sin(s0.yt) - (r.Z0 - q.Z0) * Math.cos(s0.yt), (r.X0 - q.X0) * Math.cos(s0.yt) + (r.Z0 - q.Z0) * Math.sin(s0.yt)];
    const held = f(a, b), after = Math.hypot(s3.X0 - s2.X0, s3.Z0 - s2.Z0);
    note((fw ? held[0] : held[1]) > 80 && Math.abs(fw ? held[1] : held[0]) < 25,
      `${name}: 1 s held moved ${held[0].toFixed(0)} forward, ${held[1].toFixed(0)} right`);
    note(after < 3, `${name}: stopped after the lift (moved ${after.toFixed(1)} in the 300 ms from 0.7 s after it)`);
  }
  // turn and pitch: yt from the registers; the pitch from .look's transform (its rotateX)
  { const [a, b] = await drag(R0, 45, 0, 1000, () => st(['yt']));
    await p.waitForTimeout(600); const s2 = await st(['yt']); await p.waitForTimeout(300); const s3 = await st(['yt']);
    note(b.yt - a.yt > 0.4, `turn: 1 s held turned ${(b.yt - a.yt).toFixed(2)} rad`);
    note(Math.abs(s3.yt - s2.yt) < 0.01, `turn: stopped after the lift (${(s3.yt - s2.yt).toFixed(3)} rad in 300 ms)`); }
  { const pitch = () => p.evaluate(() => { const m = new DOMMatrix(getComputedStyle(document.querySelector('.look')).transform); return Math.atan2(m.m23, m.m22); });
    const p0 = await pitch(); const [a] = await drag(R0, 0, -45, 300, pitch); await p.waitForTimeout(800); const p1 = await pitch();
    note(a - p0 > 0.15 && Math.abs(p1 - p0) < 0.02, `pitch: held up ${(a - p0).toFixed(2)} rad (0 = level), after the lift ${(p1 - p0).toFixed(3)}`); }
  await settle();
  // jump: a tap on the right stick; a drag on it doesn't jump
  { const y0 = (await st(['Y0'])).Y0; let lo = y0; await tap(R0);
    for (let k = 0; k < 25; k++) { lo = Math.min(lo, (await st(['Y0'])).Y0); await p.waitForTimeout(20); }
    note(y0 - lo > 60, `jump: a tap on the right stick rose ${(y0 - lo).toFixed(0)} units`);
    await settle(); const y1 = (await st(['Y0'])).Y0; let lo2 = y1;
    await T('touchStart', [R0]); await p.waitForTimeout(250);
    for (let k = 1; k <= 8; k++) { await T('touchMove', [[R0[0] - 5 * k, R0[1]]]); await p.waitForTimeout(16); } await T('touchEnd', []);
    for (let k = 0; k < 25; k++) { lo2 = Math.min(lo2, (await st(['Y0'])).Y0); await p.waitForTimeout(20); }
    note(y1 - lo2 < 10, `jump: a drag on the right stick (after a 250 ms rest) rose ${(y1 - lo2).toFixed(0)}`); }
  await settle();
  // tools: the top bar
  const tile = async k => { const A = await L.arena(t); return [A.left + ((307 + 118 * k) + 55) * A.u, A.top + 32 * A.u]; };
  for (const k of [1, 2, 0]) { await tap(await tile(k)); await p.waitForTimeout(250); const w = Math.round((await st(['WP'])).WP); note(w === k, `tools: tile ${k} gives weapon ${w}`); }
  // portal: after a reset (the start view), taps on the left wall and the far wall; the portal's centre projects back
  // near the tap
  await tap(await tile(3)); await p.waitForTimeout(400); await settle();
  await tap(await tile(1)); await p.waitForTimeout(250);
  const A = await L.arena(t);
  for (const [vx, vy] of [[-330, -200], [200, -180], [300, -120]]) {
    const q = [A.cx + vx * A.u, A.cy + vy * A.u]; await tap(q); await p.waitForTimeout(400);
    const s = await st(['PAs', 'PAx', 'PAy', 'PAz']); const pr = await project([s.PAx, s.PAy, s.PAz]);
    const off = Math.hypot(pr[0] - q[0], pr[1] - q[1]) / A.u;
    note(Math.round(s.PAs) > 0 && off < 25, `portal: tap at view (${vx}, ${vy}): surface ${Math.round(s.PAs)}, its centre ${off.toFixed(1)} view px from the tap`);
  }
  // a tap on the ledge's front: platforms stop the shot, the portal stays
  { const s0 = await st(['PAx', 'PAy', 'PAz']); await tap([A.cx - 60 * A.u, A.cy - 150 * A.u]); await p.waitForTimeout(400); const s1 = await st(['PAx', 'PAy', 'PAz']);
    note(Math.hypot(s1.PAx - s0.PAx, s1.PAy - s0.PAy, s1.PAz - s0.PAz) < 1, 'portal: a tap on the ledge places nothing'); }
  // tractor: tap a body (the nearest one in view), then tap elsewhere to launch it
  await tap(await tile(0)); await p.waitForTimeout(250);
  { const N = info.bodies.length; const B = await st(Array.from({length: N}, (_, i) => ['X' + i, 'Y' + i, 'Z' + i]).flat());
    const s = await st(['X0', 'Z0']); let best = null;
    for (let i = 1; i < N; i++) { const pr = await project([B['X' + i], B['Y' + i], B['Z' + i]]);
      const d = Math.hypot(B['X' + i] - s.X0, B['Z' + i] - s.Z0);
      if (pr[2] && pr[0] > A.left + 60 && pr[0] < A.left + A.u * c.VW - 60 && pr[1] > A.top + 70 && pr[1] < A.top + A.u * c.VH - 20 && d < 700 && (!best || d < best.d)) best = {i, pr, d}; }
    if (!best) note(false, 'tractor: no body in view'); else {
      await tap(best.pr); await p.waitForTimeout(400); const g = Math.round((await st(['GI'])).GI);
      note(g === best.i + 1, `tractor: a tap on body ${best.i} holds ${g - 1}`);
      await tap([A.cx, A.cy - 80 * A.u]); await p.waitForTimeout(400); const g2 = Math.round((await st(['GI'])).GI);
      note(g2 === 0, `tractor: a second tap launches it (GI ${g2})`); } }
  await t.b.close();
  console.log(fails.length ? `${fails.length} failed` : 'all passed'); process.exit(fails.length ? 1 : 0);
})();
