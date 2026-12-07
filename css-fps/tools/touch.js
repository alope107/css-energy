// node tools/touch.js out/riftlab.html: the touch controls on a phone held sideways (pass/fail, exit 1 on a failure).
// Real touch input: CDP touch events on a touch-emulated mobile viewport go through Chromium's touch and gesture
// handling as on a phone (Blink's sliders get each finger's touches; taps are gesture taps). ARCHITECTURE.md §2 "Touch".
// A finger "held still" here jitters within 0.6 px every move, as a resting thumb is assumed to (jitter.html measures it): the pads only see a
// finger that moves (see "still"), and a coordinate only on the frames that measure it.
//   mode     a coarse pointer: --tm 1, the pads and buttons shown
//   walk     the left pad pushed up and held: the player walks forward; lifted: it stops
//   strafe   the left pad pushed right: the player moves to its right
//   look     the right pad held pushed right keeps turning right, pushed up looks up; lifted: it stops
//   edge     a finger slid past a pad's edge moves only its own axis (it read as the other axis once)
//   both     the left pad walking and the right pad turning at the same time, two fingers
//   swap     the swap button cycles the guns; a finger resting on it presses once
//   resting  a thumb whose moves change by 0.01 px stays held (each move lands in the other pose)
//   still    a thumb pushed up then sending nothing keeps walking (the follower: a finger down); lifted, it stops;
//            pushed sideways first too (the slider's track scrolls, so a touch on it may pan both ways) (the limit: CSS sees a finger only as it moves)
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
  // a resting finger's jitter: within +-0.6 px, never the same point twice in a row (a two-point toggle aliased with
  // the frames: Chrome coalesces moves per frame, and an even count of them lands on the same point)
  // (a push's moves span 4 frames or more: at ~100 ms frames, 16 moves 8 ms apart all fell in one pose)
  const frames = n => p.evaluate(n => new Promise(r => { let k = 0; (function f() { if (++k > n) r(); else requestAnimationFrame(f); })(); }), n);
  const jx = k => ((k * 0.37) % 1.2) - 0.6, jy = k => ((k * 0.61) % 1.2) - 0.6;
  // move finger id from where it is by (dx, dy) over n moves (wobbling, as a finger does; the other fingers jitter in
  // place meanwhile); hold: keep the fingers there for ms, jittering
  const move = async (id, dx, dy, n = 16) => { const [x, y] = pts[id]; const rest = Object.fromEntries(Object.entries(pts).filter(([i]) => i != id));
    for (let k = 1; k <= n; k++) { pts[id] = [x + dx * k / n + jx(k), y + dy * k / n + jy(k)]; for (const i in rest) pts[i] = [rest[i][0] + jx(k + 3), rest[i][1] + jy(k + 3)];
      await send('touchMove'); await p.waitForTimeout(MS); if (k % 4 === 0) await frames(1); }
    pts[id] = [x + dx, y + dy]; Object.assign(pts, rest); };
  const hold = async (ms, ids = Object.keys(pts)) => { const base = Object.fromEntries(ids.map(i => [i, pts[i]])); const t0 = Date.now(); let k = 0;
    while (Date.now() - t0 < ms) { k++; for (const i of ids) pts[i] = [base[i][0] + jx(k), base[i][1] + jy(k)]; await send('touchMove'); await p.waitForTimeout(MS); }
    for (const i of ids) pts[i] = base[i]; };
  // a tap stays down 3 frames (a press acts on its 3rd live pass, 2 a frame: a fixed 50 ms tap fell short at ~100 ms frames)
  const tap = async q => { await down(9, q); await p.waitForTimeout(50); await frames(3); await lift(9); };
  // the physics' speed against real time (as smoke.js): two steps of 1/90 s a frame at most, so under 45 fps (a loaded
  // machine) it runs slow; the speed checks scale their thresholds by it, measured over the hold
  const fr = () => p.evaluate(() => [window.NF, performance.now()]);
  const kOf = (a, b) => Math.min(1, 2 * (b[0] - a[0]) / ((b[1] - a[1]) / 1000) / 90);
  const settle = async () => { for (let k = 0; k < 30; k++) { const a = await st(['X0', 'Y0', 'Z0']); await p.waitForTimeout(150); const b = await st(['X0', 'Y0', 'Z0']);
    if (Math.hypot(a.X0 - b.X0, a.Y0 - b.Y0, a.Z0 - b.Z0) < 0.5) return; } };
  const fwd = (s0, a, b) => [(b.X0 - a.X0) * Math.sin(s0.yt) - (b.Z0 - a.Z0) * Math.cos(s0.yt), (b.X0 - a.X0) * Math.cos(s0.yt) + (b.Z0 - a.Z0) * Math.sin(s0.yt)];
  // world point -> page px in touch mode (yaw yt, pitch PT, no roll)
  const project = async pt => {
    const s = await st(['X0', 'Y0', 'Z0', 'yt', 'PT']); const A = await L.arena(t);
    const r = [pt[0] - s.X0, pt[1] - (s.Y0 - c.EYE), pt[2] - s.Z0];
    const yaw = s.yt, pitch = s.PT,     /* (main: the pitch is PT itself, starting at PITCH) */ cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    const x1 = r[0] * cy + r[2] * sy, z1 = -r[0] * sy + r[2] * cy, y2 = r[1] * cp - z1 * sp, z2 = r[1] * sp + z1 * cp;
    return [A.cx + x1 * c.PERSP / -z2 * A.u, A.cy + y2 * c.PERSP / -z2 * A.u, z2 < 0];
  };
  const dyaw = (a, b) => ((b - a) % (2 * Math.PI) + 3 * Math.PI) % (2 * Math.PI) - Math.PI;     // YT wraps at 2 pi
  const tile = async k => { const A = await L.arena(t); return [A.left + ((307 + 118 * k) + 55) * A.u, A.top + 32 * A.u]; };
  await p.evaluate(() => { window.NF = 0; (function f() { NF++; requestAnimationFrame(f); })(); });
  await p.waitForTimeout(1500); await settle();

  { const m = await p.evaluate(() => [getComputedStyle(document.getElementById('app')).getPropertyValue('--tm').trim(),
      ...['.tpA', '.tpB', '.tbJ', '.tbF'].map(s => getComputedStyle(document.querySelector(s)).display)]);
    note(m[0] === '1' && m.slice(1).every(d => d === 'block'), `mode: --tm ${m[0]}, pads and buttons ${m.slice(1).join(' ')}`);
    // the inputs' touch-action: pan-y (as their slider containers'), so a vertical drag starts a scroll gesture
    // that scrolls nothing: that unthrottles the touch moves (ui.css); a vertical drag on a pad must not move the page
    const ta = await p.evaluate(() => [...document.querySelectorAll('.tp input,.tb input')].map(e => getComputedStyle(e).touchAction));
    note(ta.every(v => v === 'pan-y'), `mode: the pads' inputs have touch-action ${[...new Set(ta)].join(', ')}`);
}
  // the page doesn't scroll on touch: Blink makes a touch's point from its page position in 32-bit floats, and at
  // the arrow keys' scroll origin (~10,000,000 px) that is whole pixels: a resting thumb's sub-pixel moves were lost
  { const sc = await p.evaluate(() => [scrollX, scrollY]); note(sc[0] === 0 && sc[1] === 0, `mode: the page isn't scrolled on touch (${sc.join(', ')})`); }
  { const s = await st(['Z0', 'Y0', 'WP', 'GI', 'PAs', 'PBs']); note(Math.abs(s.Z0 - 380) < 1 && Math.abs(s.Y0 + 22) < 1 && Math.round(s.WP) === 0 && Math.round(s.PAs) === 3 && Math.round(s.PBs) === 5,
    `mode: nothing happened before any touch (z ${s.Z0.toFixed(1)}, y ${s.Y0.toFixed(1)}, gun ${Math.round(s.WP)}, portals on ${Math.round(s.PAs)} and ${Math.round(s.PBs)})`); }
  {
    // and it takes effect: a vertical drag on a pad starts a scroll gesture (the slider gets a pointercancel). touch-action
    // is intersected with the ancestors': none on body silently turned it off
    await p.evaluate(() => { window.PEV = []; document.getElementById('tpA').addEventListener('pointercancel', () => PEV.push(1)); });
    const c = at(PA, 0.5, 0.5); await down(0, c); for (let k = 1; k <= 12; k++) { pts[0] = [c[0], c[1] - 5 * k]; await send('touchMove'); await p.waitForTimeout(16); } await lift(0);
    const pc = await p.evaluate(() => PEV.length); note(pc > 0, `mode: a vertical drag on a pad starts a scroll gesture (pointercancel ${pc}): it lifts the touch-move throttle`);
    await p.waitForTimeout(800); await settle(); }

  // walk and strafe: one finger on the left pad, pushed 0.4 of the pad from the centre, held 1 s
  for (const [name, dx, dy, ax] of [['walk', 0, -0.4, 0], ['strafe', 0.4, 0, 1]]) {
    const s0 = await st(['X0', 'Z0', 'yt']); await down(0, at(PA, 0.5, 0.5)); await move(0, dx * PA[2], dy * PA[2]);
    const a = await st(['X0', 'Z0']); const f0 = await fr(); await hold(1000); const b = await st(['X0', 'Z0']); const k = kOf(f0, await fr()); await lift(0);
    await p.waitForTimeout(900); const s2 = await st(['X0', 'Z0']); await p.waitForTimeout(300); const s3 = await st(['X0', 'Z0']);
    const d = fwd(s0, a, b);
    note(d[ax] > 90 * k && Math.abs(d[1 - ax]) < 20, `${name}: 1 s held moved ${d[0].toFixed(0)} forward, ${d[1].toFixed(0)} right (want ${(90 * k).toFixed(0)}: physics at ${k.toFixed(2)}x)`);
    note(Math.hypot(s3.X0 - s2.X0, s3.Z0 - s2.Z0) < 3, `${name}: stopped after the lift (${Math.hypot(s3.X0 - s2.X0, s3.Z0 - s2.Z0).toFixed(1)} in 300 ms from 0.9 s after it)`);
  }
  // look: the right pad is a stick too: held pushed, the view keeps turning (or pitching)
  { const a = await st(['YT', 'PT']); await down(1, at(PB, 0.5, 0.5)); await move(1, 0.35 * PB[2], 0); const a1 = await st(['YT']);
    const f0 = await fr(); await hold(1000); const b = await st(['YT']); const k = kOf(f0, await fr()); await lift(1); await p.waitForTimeout(300); const e1 = await st(['YT']); await p.waitForTimeout(300); const e2 = await st(['YT']);
    // (at this push, 2.4 rad/s; the physics runs in slow motion on a loaded machine, and the turn with it)
    note(dyaw(a1.YT, b.YT) > 0.8 * k, `look: the right pad held pushed right turned ${dyaw(a1.YT, b.YT).toFixed(2)} rad in 1 s (want ${(0.8 * k).toFixed(2)}: physics at ${k.toFixed(2)}x)`);
    note(Math.abs(dyaw(e1.YT, e2.YT)) < 0.01 && dyaw(b.YT, e1.YT) < 0.6, `look: lifted, the turning stops within 0.3 s (it turned on ${dyaw(b.YT, e1.YT).toFixed(2)} rad, then ${dyaw(e1.YT, e2.YT).toFixed(3)})`);
    const p0 = (await st(['PT'])).PT; await down(1, at(PB, 0.5, 0.5)); await move(1, 0, -0.35 * PB[2]); await hold(400); const p1 = (await st(['PT'])).PT; await lift(1);
    note(p1 - p0 > 0.2, `look: held pushed up, looked up ${(p1 - p0).toFixed(2)} rad`);
    // the camera follows the pitch every frame: .look's rendered rotateX against PITCH + PT, sampled while pitching
    // down (an eased .look retargeted every frame stayed put on the main thread and jittered on a phone)
    await down(1, at(PB, 0.5, 0.5)); await move(1, 0, 0.35 * PB[2]);
    const lag = await p.evaluate(async P0 => { const lk = document.querySelector('.look'), ls = getComputedStyle(document.getElementById('LS')); let worst = 0;
      for (let k = 0; k < 20; k++) { await new Promise(r => requestAnimationFrame(r)); const m = new DOMMatrix(getComputedStyle(lk).transform);
        worst = Math.max(worst, Math.abs(Math.atan2(m.m23, m.m22) - parseFloat(ls.getPropertyValue('--PT')))); }
      return worst; }, c.PITCH * Math.PI / 180);
    await lift(1);
    note(lag < 0.05, `look: the camera's pitch follows the pitch register every frame (worst gap ${lag.toFixed(3)} rad over 20 frames)`); }
  // past the edge: a finger that slides off the pad keeps it; it clamps in its own axis (the other doesn't jump)
  for (const [nm, dx, dy] of [['up', 0, -0.9], ['right', 0.9, 0]]) {
    // (the pitch pushed past PMAX eases back to it, as out of a portal: wait for it to come to rest first)
    for (let k = 0, q = (await st(['PT'])).PT; k < 20; k++) { await p.waitForTimeout(100); const r = (await st(['PT'])).PT; if (Math.abs(r - q) < 0.002) break; q = r; }
    const a = await st(['YT', 'PT']); await down(1, at(PB, 0.5, 0.5)); await move(1, dx * PB[2], dy * PB[2], 24); await hold(500); const b = await st(['YT', 'PT']); await lift(1);
    await p.waitForTimeout(400);
    const other = nm === 'up' ? Math.abs(dyaw(a.YT, b.YT)) : Math.abs(b.PT - a.PT), own = nm === 'up' ? b.PT - a.PT : Math.abs(dyaw(a.YT, b.YT));     // (a turn past pi wraps: abs)
    note(other < 0.02 && own > 0.1, `edge: the look pad pushed 0.4 pad past its ${nm === 'up' ? 'top' : 'right'} edge moved its own axis ${own.toFixed(2)} rad, the other ${other.toFixed(3)}`);
  }
  await tap(await tile(3)); await p.waitForTimeout(400); await settle();     // (a reset: the look tests may leave the player facing a wall)
  { await p.evaluate(() => { window.PCE = 0; document.getElementById('tpA').addEventListener('pointercancel', () => PCE++); });
    const s0 = await st(['X0', 'Z0', 'yt']); // (pushed as the walk is, through the scroll slop, then on past the edge: pushed 0.9 in 24 moves on a slow page, the
    // vertical scroll gesture cancelled the slider before any frame in the measuring-y pose had seen it: held, y 0.5,
    // no walk. A fast flick on a phone can do the same: ARCHITECTURE §6)
    await down(0, at(PA, 0.5, 0.5)); await move(0, 0, -0.4 * PA[2]); await move(0, 0, -0.5 * PA[2], 8); const a = await st(['X0', 'Z0']); const f0 = await fr(); await hold(600); const b = await st(['X0', 'Z0']); const k = kOf(f0, await fr());
    // (for a failure's message: what the engine made of the finger: the pad's gains, the walk, its reading; pointercancels)
    const pad = await p.evaluate(() => { const lt = getComputedStyle(document.getElementById('LT')); return ['gnA', 'ghA', 'gf', 'fW', 'YA', 'XA', 'pa'].map(n => n + ' ' + (+lt.getPropertyValue('--' + n)).toFixed(2)).join(', ') + ', pointercancel ' + PCE; });
    await lift(0);
    const d = fwd(s0, a, b); note(d[0] > 30 * k && Math.abs(d[1]) < 5, `edge: the move pad pushed past its top walked ${d[0].toFixed(0)} forward, ${d[1].toFixed(1)} sideways` +
      (d[0] > 30 * k ? '' : ` (want ${(30 * k).toFixed(0)}: physics at ${k.toFixed(2)}x; held: ${pad})`));
    await p.waitForTimeout(800); }
  // both at once: walk with the left, turn with the right (after a reset: the look tests may have left the player facing a wall)
  await tap(await tile(3)); await p.waitForTimeout(400); await settle();
  { await down(0, at(PA, 0.5, 0.5)); await move(0, 0, -0.4 * PA[2]); await down(1, at(PB, 0.5, 0.5)); await move(1, 0.35 * PB[2], 0);
    const a = await st(['X0', 'Z0', 'YT']); const log = []; const f0 = await fr();
    for (let k = 0; k < 4; k++) { await hold(250); log.push(await st(['X0', 'Z0', 'YT'])); }
    const b = log[3]; const k = kOf(f0, await fr()); await lift(1); await lift(0);
    const walked = Math.hypot(b.X0 - a.X0, b.Z0 - a.Z0), turned = log.reduce((t, q, i) => t + dyaw((i ? log[i - 1] : a).YT, q.YT), 0);
    const moving = log.every((q, i) => Math.hypot(q.X0 - (i ? log[i - 1] : a).X0, q.Z0 - (i ? log[i - 1] : a).Z0) > 5 * k && dyaw((i ? log[i - 1] : a).YT, q.YT) > 0.03 * k);
    note(walked > 80 * k && turned > 0.5 * k && moving, `both: two fingers held 1 s walked ${walked.toFixed(0)} and turned ${turned.toFixed(2)} rad (physics at ${k.toFixed(2)}x; both progressing in every 250 ms: ${moving}${moving ? '' : ': ' + log.map((q, i) => { const r = i ? log[i - 1] : a; return Math.hypot(q.X0 - r.X0, q.Z0 - r.Z0).toFixed(0) + '/' + dyaw(r.YT, q.YT).toFixed(2); }).join(' ')})`); }
  await p.waitForTimeout(800); await settle();
  // resting: a thumb whose moves change by 0.01 px (under a layout unit: the slider's value doesn't change) stays held:
  // each move lands in the other pose than the last, so the reading switches halves. (Chrome drops a move that
  // doesn't change the point at all: neither the page's script nor the slider sees one.) Measured as the share of
  // frames with the move pad's gain (gnA) at 0.5 or more: before, 0.01 px moves were caught only as they crossed a
  // layout unit (~64% of frames here); with the half switch ~91%.
  { await down(0, at(PA, 0.5, 0.5)); await move(0, 0, -0.4 * PA[2]); const q = pts[0];
    const samp = p.evaluate(() => new Promise(r => { const lt = getComputedStyle(document.getElementById('LT')); const g = []; const t0 = performance.now();
      const f = () => { g.push(Math.max(parseFloat(lt.getPropertyValue('--gnA')), parseFloat(lt.getPropertyValue('--ghA')))); if (performance.now() - t0 < 1100) requestAnimationFrame(f); else r(g); }; requestAnimationFrame(f); }));
    const t0 = Date.now(); let k = 0; while (Date.now() - t0 < 1200) { k++; pts[0] = [q[0] + (k % 2) * 0.01, q[1]]; await send('touchMove'); await p.waitForTimeout(MS); }
    const g = await samp; await lift(0); const held = g.filter(v => v >= 0.5).length / g.length;
    note(held >= 0.85, `resting: moves of 0.01 px for 1.2 s held the move pad in ${(held * 100).toFixed(0)}% of ${g.length} frames`);
    await p.waitForTimeout(800); await settle(); }
  // still: a thumb pushed up and then not moving at all (a phone sends no moves for a resting thumb) keeps walking: the
  // push started a scroll gesture, and the follower shows a finger down; lifted, the walk stops. And a push that
  // starts sideways keeps going too (the track is a scroll container: panning both ways is re-enabled on it)
  await tap(await tile(3)); await p.waitForTimeout(400); await settle();     // (a reset: earlier tests may leave the player facing a wall)
  { await p.evaluate(() => { window.PCX = 0; document.getElementById('tpA').addEventListener('pointercancel', () => PCX++); });
    await down(0, at(PA, 0.5, 0.5)); await move(0, 0, -0.4 * PA[2]); const a = await st(['X0', 'Z0']); await p.waitForTimeout(700);
    if (process.env.DBG) console.log('     still mid-rest:', await p.evaluate(() => { const lt = getComputedStyle(document.getElementById('LT'));
      const ls = getComputedStyle(document.getElementById('LS')); return ['gf', 'ghA', 'gnA', 'fW', 'fX', 'YA', 'XA'].map(n => n + ' ' + (+lt.getPropertyValue('--' + n)).toFixed(3)).join('  ') + '  SC0 ' + ls.getPropertyValue('--SC0').trim() + ' aw0 ' + ls.getPropertyValue('--aw0').trim() + ' VZ0 ' + (+ls.getPropertyValue('--VZ0')).toFixed(1) + '  pointercancel ' + PCX; }));
    await p.waitForTimeout(800);
    const b = await st(['X0', 'Z0']); const f0 = await fr(); await p.waitForTimeout(300); const e = await st(['X0', 'Z0']); const k = kOf(f0, await fr()); await lift(0); await p.waitForTimeout(500);
    const f = await st(['X0', 'Z0']); await p.waitForTimeout(300); const g = await st(['X0', 'Z0']);
    note(Math.hypot(e.X0 - b.X0, e.Z0 - b.Z0) > Math.max(6, 20 * k) && Math.hypot(g.X0 - f.X0, g.Z0 - f.Z0) < 3,
      `still: a thumb pushed up, then sending nothing, kept walking (${Math.hypot(b.X0 - a.X0, b.Z0 - a.Z0).toFixed(0)} in 1.5 s, ${Math.hypot(e.X0 - b.X0, e.Z0 - b.Z0).toFixed(0)} in the next 0.3 s; want ${Math.max(6, 20 * k).toFixed(0)}: physics at ${k.toFixed(2)}x); lifted, it stopped (${Math.hypot(g.X0 - f.X0, g.Z0 - f.Z0).toFixed(1)})`); }
  await settle();
  await tap(await tile(3)); await p.waitForTimeout(400); await settle();
  { await down(0, at(PA, 0.5, 0.5)); await move(0, 0.4 * PA[2], 0); await p.waitForTimeout(1200);
    const b = await st(['X0', 'Z0']); const f0 = await fr(); await p.waitForTimeout(300); const e = await st(['X0', 'Z0']); const k = kOf(f0, await fr()); await lift(0); await p.waitForTimeout(500);
    const f = await st(['X0', 'Z0']); await p.waitForTimeout(300); const g = await st(['X0', 'Z0']);
    // (the moves scaled by the physics' speed, as the walk's: on a loaded machine it ran 17 in the 0.3 s, against ~40)
    note(Math.hypot(e.X0 - b.X0, e.Z0 - b.Z0) > Math.max(6, 20 * k) && Math.hypot(g.X0 - f.X0, g.Z0 - f.Z0) < 3,
      `still: a sideways-first push (strafe), then nothing, keeps going too (${Math.hypot(e.X0 - b.X0, e.Z0 - b.Z0).toFixed(0)} in 0.3 s after 1.2 s, want ${Math.max(6, 20 * k).toFixed(0)}: physics at ${k.toFixed(2)}x; the track scrolls, so it pans both ways); lifted, it stopped (${Math.hypot(g.X0 - f.X0, g.Z0 - f.Z0).toFixed(1)})`); }
  await settle();
  // jump: the button; then while walking
  for (const walking of [false, true]) {
    if (walking) { await down(0, at(PA, 0.5, 0.5)); await move(0, 0, -0.4 * PA[2]); }
    const jc = () => p.evaluate(() => Math.round(+getComputedStyle(document.getElementById('LT')).getPropertyValue('--JC')));
    const y0 = (await st(['Y0'])).Y0; let lo = y0; const j0 = await jc(); await down(2, at(BJ, 0.5, 0.5)); await p.waitForTimeout(40); await lift(2);
    for (let k = 0; k < 25; k++) { if (walking) await hold(16, ['0']); else await p.waitForTimeout(16); lo = Math.min(lo, (await st(['Y0'])).Y0); }
    if (walking) await lift(0);
    const j1 = await jc();
    // (walking, the player may run under the ledge or onto a platform: a smaller rise)
    note(y0 - lo > (walking ? 40 : 60), `jump: the button ${walking ? 'while the other finger walks ' : ''}rose ${(y0 - lo).toFixed(0)} units${y0 - lo > 60 ? '' : ` (press seen: ${j0 !== j1})`}`);
    await p.waitForTimeout(800); await settle();
  }
  // swap: the button cycles the guns (0 -> 1 -> 2 -> 0)
  { const seen = [Math.round((await st(['WP'])).WP)];
    for (let k = 0; k < 3; k++) { await down(4, at(await box('.tbS>i'), 0.5, 0.5)); await p.waitForTimeout(40); await lift(4); await p.waitForTimeout(300); seen.push(Math.round((await st(['WP'])).WP)); }
    note(seen.join() === '0,1,2,0', `swap: the swap button cycled the guns ${seen.join(' -> ')}`);
    // a finger resting on it (jittering) is one press, not one per jitter
    await down(4, at(await box('.tbS>i'), 0.5, 0.5)); await hold(600, ['4']); await lift(4); await p.waitForTimeout(300);
    const w = Math.round((await st(['WP'])).WP); note(w === 1, `swap: a finger resting 0.6 s on it swapped once (gun ${w}, want 1)`);
    await down(4, at(await box('.tbS>i'), 0.5, 0.5)); await p.waitForTimeout(40); await lift(4); await p.waitForTimeout(300);
    await down(4, at(await box('.tbS>i'), 0.5, 0.5)); await p.waitForTimeout(40); await lift(4); await p.waitForTimeout(300); }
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
    const s = await st(['PAs', 'PAx', 'PAy', 'PAz', 'PBs', 'PBx', 'PBy', 'PBz', 'X0', 'Y0', 'Z0', 'yt', 'PT']); const pr = await project([s.PAx, s.PAy, s.PAz]);
    const off = Math.hypot(pr[0] - q[0], pr[1] - q[1]) / A.u;
    note(Math.round(s.PAs) > 0 && off < 25, `portal: tap at view (${vx}, ${vy}): surface ${Math.round(s.PAs)}, its centre ${off.toFixed(1)} view px from the tap` +
      (off < 25 ? '' : ` (A at ${[s.PAx, s.PAy, s.PAz].map(v => v.toFixed(1))}, B on ${Math.round(s.PBs)} at ${[s.PBx, s.PBy, s.PBz].map(v => v.toFixed(1))}; player ${[s.X0, s.Y0, s.Z0].map(v => v.toFixed(1))}, yaw ${s.yt.toFixed(3)}, pitch ${s.PT.toFixed(3)})`));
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
