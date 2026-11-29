// node tools/touch.js out/riftlab.html: the touch controls on a phone held sideways (pass/fail, exit 1 on a failure).
// Real touch input: CDP touch events on a touch-emulated mobile viewport go through Chromium's touch and gesture
// handling as on a phone (Blink's sliders get each finger's touches; taps are gesture taps). ARCHITECTURE.md §2 "Touch".
// A finger "held still" here jiggles by 0.6 px diagonally every move, as a resting thumb does: the pads only see a
// finger that moves (see "still"), and a coordinate only on the frames that measure it.
//   mode     a coarse pointer: --tm 1, the pads and buttons shown
//   walk     the left pad pushed up and held: the player walks forward; lifted: it stops
//   strafe   the left pad pushed right: the player moves to its right
//   look     the right pad held pushed right keeps turning right, pushed up looks up; lifted: it stops
//   both     the left pad walking and the right pad turning at the same time, two fingers
//   swap     the swap button cycles the guns
//   still    a finger resting without moving lets go after TSTALE (the limit: CSS sees a finger only as it moves)
//   jump     the jump button jumps; and while the other finger walks
//   tools    a tap on the top bar's tiles picks the gun
//   fire     the fire button opens a portal at the crosshair
//   portal   a tap on a wall opens the portal where it was tapped (three places); one on a platform doesn't
//   tractor  a tap on a body picks it up, a tap elsewhere launches it
const L = require('./lib.js');
// a move every MS ms: at least one per frame, as a phone sends while a finger moves (Chrome coalesces the rest)
const MS = 8;
const PAGE = {viewport: {width: 915, height: 412}, deviceScaleFactor: 2.625, isMobile: true, hasTouch: true};
(async () => {
  const fails = []; const note = (ok, msg) => { console.log((ok ? 'ok   ' : 'FAIL ') + msg); if (!ok) fails.push(msg); };
  const t = await L.open(process.argv[2] || 'out/riftlab.html', {page: PAGE});
  const {p, cdp, info} = t; const c = info.consts;
  // fingers: pts[id] = [x, y]; send() reports them all (a finger left out is lifted)
  const pts = {};
  const send = type => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: Object.entries(pts).map(([id, [x, y]]) => ({x, y, id: +id}))});
  const down = async (id, q) => { pts[id] = q; await send('touchStart'); };
  const lift = async id => { delete pts[id]; await send(Object.keys(pts).length ? 'touchMove' : 'touchEnd'); };
  const st = n => L.state(p, n);
  const box = sel => p.evaluate(s => { const b = document.querySelector(s).getBoundingClientRect(); return [b.left, b.top, b.width]; }, sel);
  const PA = await box('.tpA>i'), PB = await box('.tpB>i'), BJ = await box('.tbJ>i'), BF = await box('.tbF>i');
  const at = (o, u, v) => [o[0] + u * o[2], o[1] + v * o[2]];
  // move finger id from where it is by (dx, dy) over n moves (wobbling 0.6 px, as a finger does); hold: keep the fingers
  // there for ms, jiggling
  const move = async (id, dx, dy, n = 16) => { const [x, y] = pts[id]; for (let k = 1; k <= n; k++) { const w = (k % 2) * 0.6; pts[id] = [x + dx * k / n + w, y + dy * k / n + w]; await send('touchMove'); await p.waitForTimeout(MS); } pts[id] = [x + dx, y + dy]; };
  const hold = async (ms, ids = Object.keys(pts)) => { const base = Object.fromEntries(ids.map(i => [i, pts[i]])); const t0 = Date.now(); let k = 0;
    while (Date.now() - t0 < ms) { k++; for (const i of ids) pts[i] = [base[i][0] + (k % 2) * 0.6, base[i][1] + (k % 2) * 0.6]; await send('touchMove'); await p.waitForTimeout(MS); }
    for (const i of ids) pts[i] = base[i]; };
  const tap = async q => { await down(9, q); await p.waitForTimeout(50); await lift(9); };
  const settle = async () => { for (let k = 0; k < 30; k++) { const a = await st(['X0', 'Y0', 'Z0']); await p.waitForTimeout(150); const b = await st(['X0', 'Y0', 'Z0']);
    if (Math.hypot(a.X0 - b.X0, a.Y0 - b.Y0, a.Z0 - b.Z0) < 0.5) return; } };
  const fwd = (s0, a, b) => [(b.X0 - a.X0) * Math.sin(s0.yt) - (b.Z0 - a.Z0) * Math.cos(s0.yt), (b.X0 - a.X0) * Math.cos(s0.yt) + (b.Z0 - a.Z0) * Math.sin(s0.yt)];
  // world point -> page px in touch mode (yaw yt, pitch PITCH + PT)
  const project = async pt => {
    const s = await st(['X0', 'Y0', 'Z0', 'yt', 'PT']); const A = await L.arena(t);
    const r = [pt[0] - s.X0, pt[1] - (s.Y0 - c.EYE), pt[2] - s.Z0];
    const yaw = s.yt, pitch = c.PITCH * Math.PI / 180 + s.PT, cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    const x1 = r[0] * cy + r[2] * sy, z1 = -r[0] * sy + r[2] * cy, y2 = r[1] * cp - z1 * sp, z2 = r[1] * sp + z1 * cp;
    return [A.cx + x1 * c.PERSP / -z2 * A.u, A.cy + y2 * c.PERSP / -z2 * A.u, z2 < 0];
  };
  const dyaw = (a, b) => ((b - a) % (2 * Math.PI) + 3 * Math.PI) % (2 * Math.PI) - Math.PI;     // YT wraps at 2 pi
  const tile = async k => { const A = await L.arena(t); return [A.left + ((307 + 118 * k) + 55) * A.u, A.top + 32 * A.u]; };
  await p.waitForTimeout(1500); await settle();

  { const m = await p.evaluate(() => [getComputedStyle(document.getElementById('app')).getPropertyValue('--tm').trim(),
      ...['.tpA', '.tpB', '.tbJ', '.tbF'].map(s => getComputedStyle(document.querySelector(s)).display)]);
    note(m[0] === '1' && m.slice(1).every(d => d === 'block'), `mode: --tm ${m[0]}, pads and buttons ${m.slice(1).join(' ')}`); }
  { const s = await st(['Z0', 'Y0', 'WP', 'GI', 'PAs', 'PBs']); note(Math.abs(s.Z0 - 380) < 1 && Math.abs(s.Y0 + 22) < 1 && Math.round(s.WP) === 0 && Math.round(s.PAs) === 3 && Math.round(s.PBs) === 5,
    `mode: nothing happened before any touch (z ${s.Z0.toFixed(1)}, y ${s.Y0.toFixed(1)}, gun ${Math.round(s.WP)}, portals on ${Math.round(s.PAs)} and ${Math.round(s.PBs)})`); }

  // walk and strafe: one finger on the left pad, pushed 0.4 of the pad from the centre, held 1 s
  for (const [name, dx, dy, ax] of [['walk', 0, -0.4, 0], ['strafe', 0.4, 0, 1]]) {
    const s0 = await st(['X0', 'Z0', 'yt']); await down(0, at(PA, 0.5, 0.5)); await move(0, dx * PA[2], dy * PA[2]);
    const a = await st(['X0', 'Z0']); await hold(1000); const b = await st(['X0', 'Z0']); await lift(0);
    await p.waitForTimeout(900); const s2 = await st(['X0', 'Z0']); await p.waitForTimeout(300); const s3 = await st(['X0', 'Z0']);
    const d = fwd(s0, a, b);
    note(d[ax] > 90 && Math.abs(d[1 - ax]) < 20, `${name}: 1 s held moved ${d[0].toFixed(0)} forward, ${d[1].toFixed(0)} right`);
    note(Math.hypot(s3.X0 - s2.X0, s3.Z0 - s2.Z0) < 3, `${name}: stopped after the lift (${Math.hypot(s3.X0 - s2.X0, s3.Z0 - s2.Z0).toFixed(1)} in 300 ms from 0.9 s after it)`);
  }
  // look: the right pad is a stick too: held pushed, the view keeps turning (or pitching)
  { const a = await st(['YT', 'PT']); await down(1, at(PB, 0.5, 0.5)); await move(1, 0.35 * PB[2], 0); const a1 = await st(['YT']);
    await hold(1000); const b = await st(['YT']); await lift(1); await p.waitForTimeout(900); const e1 = await st(['YT']); await p.waitForTimeout(300); const e2 = await st(['YT']);
    note(dyaw(a1.YT, b.YT) > 1.2, `look: the right pad held pushed right turned ${dyaw(a1.YT, b.YT).toFixed(2)} rad in 1 s`);
    note(Math.abs(dyaw(e1.YT, e2.YT)) < 0.01, `look: lifted, the turning stops (${dyaw(e1.YT, e2.YT).toFixed(3)} rad in 300 ms from 0.9 s after)`);
    const p0 = (await st(['PT'])).PT; await down(1, at(PB, 0.5, 0.5)); await move(1, 0, -0.35 * PB[2]); await hold(400); const p1 = (await st(['PT'])).PT; await lift(1);
    note(p1 - p0 > 0.2, `look: held pushed up, looked up ${(p1 - p0).toFixed(2)} rad`); }
  // both at once: walk with the left, turn with the right
  { await down(0, at(PA, 0.5, 0.5)); await move(0, 0, -0.4 * PA[2]); await down(1, at(PB, 0.5, 0.5)); await move(1, 0.35 * PB[2], 0);
    const a = await st(['X0', 'Z0', 'YT']); const log = [];
    for (let k = 0; k < 4; k++) { await hold(250); log.push(await st(['X0', 'Z0', 'YT'])); }
    const b = log[3]; await lift(1); await lift(0);
    const walked = Math.hypot(b.X0 - a.X0, b.Z0 - a.Z0), turned = log.reduce((t, q, i) => t + dyaw((i ? log[i - 1] : a).YT, q.YT), 0);
    const moving = log.every((q, i) => Math.hypot(q.X0 - (i ? log[i - 1] : a).X0, q.Z0 - (i ? log[i - 1] : a).Z0) > 5 && dyaw((i ? log[i - 1] : a).YT, q.YT) > 0.03);
    note(walked > 150 && turned > 1 && moving, `both: two fingers held 1 s walked ${walked.toFixed(0)} and turned ${turned.toFixed(2)} rad (both progressing in every 250 ms: ${moving})`); }
  await p.waitForTimeout(800); await settle();
  // still: a finger that doesn't move at all is lost after TSTALE
  { await down(0, at(PA, 0.5, 0.5)); await move(0, 0, -0.4 * PA[2]); const a = await st(['X0', 'Z0']); await p.waitForTimeout(1200);
    const b = await st(['X0', 'Z0']); await p.waitForTimeout(300); const e = await st(['X0', 'Z0']); await lift(0);
    note(Math.hypot(e.X0 - b.X0, e.Z0 - b.Z0) < 3, `still: a resting finger stops the walk after TSTALE (moved ${Math.hypot(b.X0 - a.X0, b.Z0 - a.Z0).toFixed(0)} in 1.2 s, then ${Math.hypot(e.X0 - b.X0, e.Z0 - b.Z0).toFixed(1)})`); }
  await settle();
  // jump: the button; then while walking
  for (const walking of [false, true]) {
    if (walking) { await down(0, at(PA, 0.5, 0.5)); await move(0, 0, -0.4 * PA[2]); }
    const y0 = (await st(['Y0'])).Y0; let lo = y0; await down(2, at(BJ, 0.5, 0.5)); await p.waitForTimeout(40); await lift(2);
    for (let k = 0; k < 25; k++) { if (walking) await hold(16, ['0']); else await p.waitForTimeout(16); lo = Math.min(lo, (await st(['Y0'])).Y0); }
    if (walking) await lift(0);
    note(y0 - lo > 60, `jump: the button ${walking ? 'while the other finger walks ' : ''}rose ${(y0 - lo).toFixed(0)} units`);
    await p.waitForTimeout(800); await settle();
  }
  // swap: the button cycles the guns (0 -> 1 -> 2 -> 0)
  { const seen = [Math.round((await st(['WP'])).WP)];
    for (let k = 0; k < 3; k++) { await down(4, at(await box('.tbS>i'), 0.5, 0.5)); await p.waitForTimeout(40); await lift(4); await p.waitForTimeout(300); seen.push(Math.round((await st(['WP'])).WP)); }
    note(seen.join() === '0,1,2,0', `swap: the swap button cycled the guns ${seen.join(' -> ')}`); }
  // tools: the top bar (single taps)
  for (const k of [1, 2, 0]) { await tap(await tile(k)); await p.waitForTimeout(250); const w = Math.round((await st(['WP'])).WP); note(w === k, `tools: tile ${k} gives weapon ${w}`); }
  // reset (the start view, PT 0), then the fire button with the rift gun: the portal at the crosshair
  await tap(await tile(3)); await p.waitForTimeout(400); await settle();
  await tap(await tile(1)); await p.waitForTimeout(250);
  const A = await L.arena(t);
  { await down(3, at(BF, 0.5, 0.5)); await p.waitForTimeout(40); await lift(3); await p.waitForTimeout(400);
    const s = await st(['PAs', 'PAx', 'PAy', 'PAz']); const pr = await project([s.PAx, s.PAy, s.PAz]);
    // the crosshair (5 degrees down) meets the floor before the far wall
    const off = Math.hypot(pr[0] - A.cx, pr[1] - A.cy) / A.u;
    note(Math.round(s.PAs) === 1 && off < 15, `fire: the fire button opened portal A on surface ${Math.round(s.PAs)}, ${off.toFixed(1)} view px from the crosshair`); }
  // portal: taps on the left wall and the far wall
  for (const [vx, vy] of [[-330, -200], [200, -180], [300, -120]]) {
    const q = [A.cx + vx * A.u, A.cy + vy * A.u]; await tap(q); await p.waitForTimeout(400);
    const s = await st(['PAs', 'PAx', 'PAy', 'PAz']); const pr = await project([s.PAx, s.PAy, s.PAz]);
    const off = Math.hypot(pr[0] - q[0], pr[1] - q[1]) / A.u;
    note(Math.round(s.PAs) > 0 && off < 25, `portal: tap at view (${vx}, ${vy}): surface ${Math.round(s.PAs)}, its centre ${off.toFixed(1)} view px from the tap`);
  }
  { const s0 = await st(['PAx', 'PAy', 'PAz']); await tap([A.cx - 60 * A.u, A.cy - 150 * A.u]); await p.waitForTimeout(400); const s1 = await st(['PAx', 'PAy', 'PAz']);
    note(Math.hypot(s1.PAx - s0.PAx, s1.PAy - s0.PAy, s1.PAz - s0.PAz) < 1, 'portal: a tap on the ledge places nothing'); }
  // tractor: tap a body, then tap elsewhere to launch it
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
