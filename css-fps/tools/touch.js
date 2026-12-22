// node tools/touch.js out/cascade.html [walk,tap,…]: the touch controls on a phone held sideways (pass/fail, exit 1 on a failure).
// Real touch input: CDP touch events on a touch-emulated mobile viewport go through Chromium's touch and gesture
// handling as on a phone (Blink's sliders get each finger's touches; taps are gesture taps).
// A stick stays where its finger left it and goes on pushing until it's dragged or tapped back (src/sticks.py), so each
// check puts its stick back.
//   mode     a coarse pointer: --tm 1, the sticks and buttons shown, both discs in the middle and white
//   walk     the left stick pushed up: the player walks forward, and still does a second after the finger left; the disc is
//            where the finger was, gold; a tap in the middle puts it back, white, and the player stops
//   strafe   the same to the right, dragged back instead
//   look     the right stick pushed right keeps turning right, pushed up looks up, after the lift too; tapped back, it stops
//   dead     a stick inside the dead zone is white and pushes nothing; just past it, gold and pushing
//   tap      one tap sets both x and y, anywhere on the pad, twice in one row too, however quick; the middle always centres
//   grab     a finger landing on a disc that was left pushed doesn't move it by more than a row
//   edge     a finger slid past a pad's edge moves only its own axis; the disc stops at the ring
//   both     the left stick walking and the right one turning at the same time, two fingers, then none
//   keep     a stick left pushed doesn't creep
//   swap     the swap button cycles the guns; a finger resting on it presses once
//   resting  a thumb whose moves change by 0.01 px stays held (each move lands in the other pose)
//   still    a thumb pushed up then sending nothing keeps walking (the follower: a finger down); lifted, it stops;
//            pushed sideways first too (the slider's track scrolls, so a touch on it may pan both ways) (the limit: CSS sees a finger only as it moves)
//   tools    a tap on the top bar's tiles picks the gun
//   fire     the fire button opens a portal at the crosshair
//   portal   a tap on a wall opens the portal where it was tapped (three places); one on a platform doesn't
//   tractor  a tap on a body picks it up, a tap elsewhere launches it
const L = require('./lib.js');
const V = require('../../shared/js/verdict.js')();
// the sticks' sizes (sticks.py): px from the middle: the dead zone, the disc's travel, half the pad
const DEAD = 18, REACH = 64, HALF = 118;
// a move every MS ms: at least one per frame, as a phone sends while a finger moves (Chrome coalesces the rest)
const MS = 8;
const {PHONE_LANDSCAPE: PAGE, fingers} = require('../../shared/js/touch.js');
const ONLY = process.argv[3] ? process.argv[3].split(',') : null, want = (...n) => !ONLY || n.some(k => ONLY.includes(k));     // (the checks to run: all)
(async () => {
  // (a message's text before its first ': ' names the check)
  const note = (ok, msg) => { const k = msg.indexOf(': '); return k > 0 ? V.ok(msg.slice(0, k), ok, msg.slice(k + 2)) : V.ok(msg, ok); };
  const t = await L.open(process.argv[2] || 'out/cascade.html', {page: PAGE});
  const {p, cdp, info} = t; const c = info.consts;
  // fingers: pts[id] = [x, y]; send() reports them all (a finger left out is lifted)
  const {pts, send, down, lift} = fingers(cdp);
  const st = n => L.state(p, n);
  const box = sel => p.evaluate(s => { const b = document.querySelector(s).getBoundingClientRect(); return [b.left, b.top, b.width]; }, sel);
  const PA = await box('.skA'), PB = await box('.skB'), BF = await box('.tbF>i');
  const at = (o, u, v) => [o[0] + u * o[2], o[1] + v * o[2]];
  // a stick: what it reads (x, y: half pads from the middle), where its disc is drawn (the same, and whether it's gold)
  const stick = P => p.evaluate(P => { const s = document.querySelector('.sk' + P), g = getComputedStyle(s), d = s.querySelector('.skd');
    const a = s.getBoundingClientRect(), b = d.getBoundingClientRect(), v = n => +g.getPropertyValue('--' + n);
    const blue = e => +getComputedStyle(e).borderTopColor.match(/[\d.]+/g)[2], gold = blue(d) < 100;
    if (gold !== blue(s.querySelector('.skg')) < 100) throw new Error(`stick ${P}: the disc is ${gold ? 'gold' : 'white'}, its rim isn't`);
    return {x: 2 * v('skx') - 1, y: 2 * v('sky') - 1, dx: (b.left + b.width / 2 - a.left) / a.width * 2 - 1, dy: (b.top + b.height / 2 - a.top) / a.height * 2 - 1, gold}; }, P);
  const say = s => `(${s.dx.toFixed(2)}, ${s.dy.toFixed(2)}) ${s.gold ? 'gold' : 'white'}`;
  const near = (s, x, y, e = 0.03) => Math.abs(s.dx - x) < e && Math.abs(s.dy - y) < e;
  // a tap on a stick's pad (u, v from its middle, half pads); a tap in the middle puts it back
  const poke = async (o, u = 0, v = 0, ms = 50) => { await down(8, at(o, 0.5 + u / 2, 0.5 + v / 2)); await p.waitForTimeout(ms); await lift(8); await frames(4); };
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
  // the physics' speed against real time (as smoke.js): two steps of 1/RATE s a frame at most (lib.js rateOf), so on
  // a loaded machine (under 30 fps) it runs slow; the speed checks scale their thresholds by it, measured over the hold
  const fr = () => p.evaluate(() => [window.NF, performance.now()]);
  const kOf = (a, b) => Math.min(1, 2 * (b[0] - a[0]) / ((b[1] - a[1]) / 1000) / L.rateOf(t));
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

  if (want('mode')) {
  { const m = await p.evaluate(() => [getComputedStyle(document.getElementById('app')).getPropertyValue('--tm').trim(),
      ...['.skA', '.skB', '.tbF', '.tbS'].map(s => getComputedStyle(document.querySelector(s)).display)]);
    note(m[0] === '1' && m.slice(1).every(d => d === 'block'), `mode: --tm ${m[0]}, sticks and buttons ${m.slice(1).join(' ')}`);
    // the inputs' touch-action: pan-y (as their slider containers'), so a vertical drag starts a scroll gesture
    // that scrolls nothing: that unthrottles the touch moves (ui.css); a vertical drag on a pad must not move the page
    const ta = await p.evaluate(() => [...document.querySelectorAll('.skh input,.tb input')].map(e => getComputedStyle(e).touchAction));
    note(ta.every(v => v === 'pan-y'), `mode: the sliders have touch-action ${[...new Set(ta)].join(', ')}`);
}
  { const a = await stick('A'), b = await stick('B'); note(near(a, 0, 0, 0.01) && near(b, 0, 0, 0.01) && !a.gold && !b.gold, `mode: before any touch the discs are at ${say(a)} and ${say(b)}`); }
  // the page doesn't scroll on touch: Blink makes a touch's point from its page position in 32-bit floats, and at
  // the arrow keys' scroll origin (millions of px in) that is whole pixels
  { const sc = await p.evaluate(() => [scrollX, scrollY]); note(sc[0] === 0 && sc[1] === 0, `mode: the page isn't scrolled on touch (${sc.join(', ')})`); }
  { const s = await st(['Z0', 'Y0', 'WP', 'GI', 'PAs', 'PBs']); note(Math.abs(s.Z0 - 380) < 1 && Math.abs(s.Y0 + 22) < 1 && Math.round(s.WP) === 0 && Math.round(s.PAs) === 0 && Math.round(s.PBs) === 0,
    `mode: nothing happened before any touch (z ${s.Z0.toFixed(1)}, y ${s.Y0.toFixed(1)}, gun ${Math.round(s.WP)}, portals on ${Math.round(s.PAs)} and ${Math.round(s.PBs)})`); }
  {
    // and it takes effect: a vertical drag on a pad starts a scroll gesture (the slider gets a pointercancel). touch-action
    // is intersected with the ancestors': none on body silently turned it off
    await p.evaluate(() => { window.PEV = []; document.querySelector('.skA').addEventListener('pointercancel', () => PEV.push(1)); });
    const c = at(PA, 0.5, 0.5); await down(0, c); for (let k = 1; k <= 12; k++) { pts[0] = [c[0], c[1] - 5 * k]; await send('touchMove'); await p.waitForTimeout(16); } await lift(0);
    const pc = await p.evaluate(() => PEV.length); note(pc > 0, `mode: a vertical drag on a pad starts a scroll gesture (pointercancel ${pc}): it lifts the touch-move throttle`);
    await poke(PA); await settle(); }
  }

  // walk and strafe: pushed, let go, 1 s measured with no finger down, then put back (by a tap; dragged)
  for (const [name, dx, dy, ax] of [['walk', 0, -0.25, 0], ['strafe', 0.25, 0, 1]]) {
    if (!want(name)) continue;
    const s0 = await st(['X0', 'Z0', 'yt']); await down(0, at(PA, 0.5, 0.5)); await move(0, dx * PA[2], dy * PA[2]); await lift(0); await p.waitForTimeout(200);
    const a = await st(['X0', 'Z0']); const f0 = await fr(); await p.waitForTimeout(1000); const b = await st(['X0', 'Z0']); const k = kOf(f0, await fr()); const w = await stick('A');
    if (name === 'walk') await poke(PA); else { await down(0, at(PA, 0.5 + dx, 0.5 + dy)); await move(0, -dx * PA[2], -dy * PA[2]); await lift(0); await frames(4); }
    const w2 = await stick('A'); await p.waitForTimeout(900); const s2 = await st(['X0', 'Z0']); await p.waitForTimeout(300); const s3 = await st(['X0', 'Z0']);
    const d = fwd(s0, a, b);
    note(d[ax] > 90 * k && Math.abs(d[1 - ax]) < 20, `${name}: 1 s after the finger left moved ${d[0].toFixed(0)} forward, ${d[1].toFixed(0)} right (want ${(90 * k).toFixed(0)}: physics at ${k.toFixed(2)}x)`);
    note(near(w, 2 * dx, 2 * dy, 0.06) && w.gold, `${name}: the disc stayed at ${say(w)}, want (${2 * dx}, ${2 * dy}) gold`);
    note(near(w2, 0, 0, 0.1) && !w2.gold && Math.hypot(s3.X0 - s2.X0, s3.Z0 - s2.Z0) < 3, `${name}: ${name === 'walk' ? 'tapped' : 'dragged'} back to ${say(w2)}, stopped (${Math.hypot(s3.X0 - s2.X0, s3.Z0 - s2.Z0).toFixed(1)} in 300 ms from 0.9 s after it)`);
  }
  // look: the right stick, the same: pushed and let go, the view keeps turning (or pitching)
  if (want('look')) { await down(1, at(PB, 0.5, 0.5)); await move(1, 0.25 * PB[2], 0); await lift(1); await p.waitForTimeout(200); const a1 = await st(['YT']);
    const f0 = await fr(); await p.waitForTimeout(1000); const b = await st(['YT']); const k = kOf(f0, await fr()); await poke(PB); await p.waitForTimeout(200); const e1 = await st(['YT']); await p.waitForTimeout(300); const e2 = await st(['YT']);
    // (at this push, 2.8 rad/s; the physics runs in slow motion on a loaded machine, and the turn with it; past pi it wraps)
    const t1 = (dyaw(a1.YT, b.YT) + 2 * Math.PI) % (2 * Math.PI);
    note(t1 > 0.8 * k, `look: the right stick left pushed right turned ${t1.toFixed(2)} rad in 1 s (want ${(0.8 * k).toFixed(2)}: physics at ${k.toFixed(2)}x)`);
    note(Math.abs(dyaw(e1.YT, e2.YT)) < 0.001, `look: tapped back, the turning stopped (${dyaw(e1.YT, e2.YT).toFixed(4)} rad in 0.3 s)`);
    const p0 = (await st(['PT'])).PT; await down(1, at(PB, 0.5, 0.5)); await move(1, 0, -0.25 * PB[2]); await lift(1); await p.waitForTimeout(400); const p1 = (await st(['PT'])).PT; await poke(PB);
    note(p1 - p0 > 0.2, `look: left pushed up, looked up ${(p1 - p0).toFixed(2)} rad`);
    // the camera follows the pitch every frame: .look's rendered rotateX against PITCH + PT, sampled while pitching
    // down (an eased .look retargeted every frame stayed put on the main thread and jittered on a phone)
    await down(1, at(PB, 0.5, 0.5)); await move(1, 0, 0.25 * PB[2]);
    const lag = await p.evaluate(async P0 => { const lk = document.querySelector('.look'), ls = getComputedStyle(document.getElementById('LS')); let worst = 0;
      for (let k = 0; k < 20; k++) { await new Promise(r => requestAnimationFrame(r)); const m = new DOMMatrix(getComputedStyle(lk).transform);
        worst = Math.max(worst, Math.abs(Math.atan2(m.m23, m.m22) - parseFloat(ls.getPropertyValue('--PT')))); }
      return worst; }, c.PITCH * Math.PI / 180);
    await lift(1); await poke(PB);
    note(lag < 0.05, `look: the camera's pitch follows the pitch register every frame (worst gap ${lag.toFixed(3)} rad over 20 frames)`); }
  // dead: the zone's edge (sticks.py DEAD, on each axis), by drags that end each side of it (a
  // drag from the middle is dropped until it leaves the touch slop, so these start outside)
  if (want('dead')) { const D = DEAD / HALF, res = [];
    for (const [u, gold] of [[D - 0.04, false], [D + 0.04, true]]) { await down(1, at(PB, 0.5 + 0.3, 0.5)); await move(1, (u - 0.6) / 2 * PB[2], 0); await hold(100); await lift(1); await frames(4);
      const s = await stick('B'), a = await st(['YT']); await p.waitForTimeout(300); const b = await st(['YT']); const turned = Math.abs(dyaw(a.YT, b.YT)); res.push(`${say(s)} turned ${turned.toFixed(3)}`);
      if (s.gold !== gold || (turned > 0.001) !== gold) res.bad = true; }
    note(!res.bad, `dead: just inside the dead zone and just outside it: ${res.join('; ')} rad in 0.3 s`); await poke(PB); }
  // tap: a tap is one touch event, read by one slider in one pose; its row gives y (within 12.5 px of 118: 0.106)
  if (want('tap')) { let worst = [0, 0], bad = [], n = 0;
    const spots = [[0.5, -0.4], [0.5, 0.4], [0.5, 0.4], [-0.45, 0.05], [0, -0.66], [0, -0.66], [0.02, 0.62], [-0.3, -0.3], [0.66, 0]];
    for (const [i, [u, v]] of spots.entries()) for (const [x, y] of [[u, v], [0.1 * (i % 3 - 1), 0.1 * (i % 2)]]) {
      await poke(PB, x, y, i % 2 ? 20 : 70); const s = await stick('B'); n++; const mid = y !== v || x !== u;
      worst = [Math.max(worst[0], Math.abs(s.x - x)), Math.max(worst[1], Math.abs(s.y - y))];
      if (Math.abs(s.x - x) > 0.02 || Math.abs(s.y - y) > 0.11 || s.gold === mid) bad.push(`(${x}, ${y}): ${say(s)}`); }
    note(!bad.length, `tap: ${n} taps, pushed and back to the middle in turn: x within ${worst[0].toFixed(3)}, y within ${worst[1].toFixed(3)} of half a pad, gold only out of the middle${bad.length ? '; wrong: ' + bad.join(', ') : ''}`); }
  // ... and from past every edge (a kept 0 or 1, the end of its cell's old range, held on to the push)
  if (want('tap')) { const bad = []; for (const [u, v] of [[0, -1], [0, 1], [-1, 0], [1, 0]]) { const n = v > 0 ? 0.55 : 0.9; await down(1, at(PB, 0.5, 0.5)); await move(1, u * n * PB[2], v * n * PB[2]); await lift(1); await frames(4);
      const a = await stick('B'); await poke(PB); const b = await stick('B'); if (!near(a, u * REACH / HALF, v * REACH / HALF) || !near(b, 0, 0, 0.01) || b.gold) bad.push(`${say(a)} -> ${say(b)}`); }
    note(!bad.length, `tap: dragged past each of the four edges, one tap in the middle puts it back${bad.length ? '; wrong: ' + bad.join(', ') : ''}`); }
  // grab: a finger landing on a disc left pushed (in the row of the slider used last, and in another's)
  if (want('grab')) { const bad = []; let worst = 0;
    for (const [u, v] of [[0, -0.5], [0.4, 0.3], [-0.5, 0]]) { await down(1, at(PB, 0.5, 0.5)); await move(1, u / 2 * PB[2], v / 2 * PB[2]); await lift(1); await frames(4); const a = await stick('B');
      for (let k = 0; k < 2; k++) { await down(1, at(PB, 0.5 + u / 2, 0.5 + v / 2)); await frames(4); const b = await stick('B'); const d = Math.hypot(b.dx - a.dx, b.dy - a.dy); worst = Math.max(worst, d); if (d > 0.12) bad.push(`${say(a)} -> ${say(b)}`); await lift(1); await frames(2); } }
    note(!bad.length, `grab: a finger landing on a disc left pushed moved it ${worst.toFixed(3)} of half a pad at most (a row's half: 0.106)${bad.length ? '; wrong: ' + bad.join(', ') : ''}`); await poke(PB); }
  // past the edge: a finger that slides off the pad keeps it; it clamps in its own axis (the other doesn't jump)
  for (const [nm, dx, dy] of [['up', 0, -0.9], ['right', 0.9, 0]]) {
    if (!want('edge')) continue;
    // (the pitch pushed past PMAX eases back to it, as out of a portal: wait for it to come to rest first)
    for (let k = 0, q = (await st(['PT'])).PT; k < 20; k++) { await p.waitForTimeout(100); const r = (await st(['PT'])).PT; if (Math.abs(r - q) < 0.002) break; q = r; }
    const a = await st(['YT', 'PT']); await down(1, at(PB, 0.5, 0.5)); await move(1, dx * PB[2], dy * PB[2], 24); await hold(300); const b = await st(['YT', 'PT']); const w = await stick('B'); await lift(1); await poke(PB);
    await p.waitForTimeout(400);
    const other = nm === 'up' ? Math.abs(dyaw(a.YT, b.YT)) : Math.abs(b.PT - a.PT), own = nm === 'up' ? b.PT - a.PT : Math.abs(dyaw(a.YT, b.YT));     // (a turn past pi wraps: abs)
    note(other < 0.02 && own > 0.1, `edge: the look stick pushed 0.4 pad past its ${nm === 'up' ? 'top' : 'right'} edge moved its own axis ${own.toFixed(2)} rad, the other ${other.toFixed(3)}`);
    note(Math.abs(Math.hypot(w.dx, w.dy) - REACH / HALF) < 0.03 && w.gold, `edge: its disc stopped at the ring: ${say(w)}`);
  }
  await tap(await tile(3)); await p.waitForTimeout(400); await settle();     // (a reset: the look tests may leave the player facing a wall)
  if (want('edge')) { const s0 = await st(['X0', 'Z0', 'yt']);
    await down(0, at(PA, 0.5, 0.5)); await move(0, 0, -0.9 * PA[2], 8); await lift(0); await p.waitForTimeout(100);     // (a fast flick, let go past the edge)
    const a = await st(['X0', 'Z0']); const f0 = await fr(); await p.waitForTimeout(600); const b = await st(['X0', 'Z0']); const k = kOf(f0, await fr()); const w = await stick('A'); await poke(PA);
    const d = fwd(s0, a, b); note(d[0] > 30 * k && Math.abs(d[1]) < 5, `edge: the move stick flicked past its top walked ${d[0].toFixed(0)} forward, ${d[1].toFixed(1)} sideways (want ${(30 * k).toFixed(0)}: physics at ${k.toFixed(2)}x; the disc ${say(w)})`); }
  // both at once: walk with the left, turn with the right (after a reset: the look tests may have left the player facing a wall)
  await tap(await tile(3)); await p.waitForTimeout(400); await settle();
  if (want('both')) { await down(0, at(PA, 0.5, 0.5)); await move(0, 0, -0.3 * PA[2]); await down(1, at(PB, 0.5, 0.5)); await move(1, 0.2 * PB[2], 0);
    const a = await st(['X0', 'Z0', 'YT']); const log = []; const f0 = await fr();
    for (let k = 0; k < 4; k++) { if (k < 2) await hold(250); else { if (k === 2) { await lift(1); await lift(0); } await p.waitForTimeout(250); } log.push(await st(['X0', 'Z0', 'YT'])); }
    const b = log[3]; const k = kOf(f0, await fr()); await poke(PA); await poke(PB);
    const walked = Math.hypot(b.X0 - a.X0, b.Z0 - a.Z0), turned = log.reduce((t, q, i) => t + dyaw((i ? log[i - 1] : a).YT, q.YT), 0);
    const moving = log.every((q, i) => Math.hypot(q.X0 - (i ? log[i - 1] : a).X0, q.Z0 - (i ? log[i - 1] : a).Z0) > 5 * k && dyaw((i ? log[i - 1] : a).YT, q.YT) > 0.03 * k);
    note(walked > 80 * k && turned > 0.5 * k && moving, `both: two sticks pushed 1 s, the fingers gone halfway, walked ${walked.toFixed(0)} and turned ${turned.toFixed(2)} rad (physics at ${k.toFixed(2)}x; both progressing in every 250 ms: ${moving}${moving ? '' : ': ' + log.map((q, i) => { const r = i ? log[i - 1] : a; return Math.hypot(q.X0 - r.X0, q.Z0 - r.Z0).toFixed(0) + '/' + dyaw(r.YT, q.YT).toFixed(2); }).join(' ')})`); }
  // keep: left pushed (the right one, up: the pitch stops at its limit), the reading is the same 2 s later to the last bit
  // that matters (the cells keep whole px)
  if (want('keep')) { await poke(PB, 0.31, -0.5); const a = await stick('B'); await p.waitForTimeout(2000); const b = await stick('B'); await poke(PB);
    note(a.x === b.x && a.y === b.y, `keep: left pushed for 2 s, the stick read (${a.x.toFixed(4)}, ${a.y.toFixed(4)}), then (${b.x.toFixed(4)}, ${b.y.toFixed(4)})`); }
  await settle();
  // swap: the button cycles the guns (0 -> 1 -> 2 -> 0)
  if (want('swap')) { const seen = [Math.round((await st(['WP'])).WP)];
    for (let k = 0; k < 3; k++) { await down(4, at(await box('.tbS>i'), 0.5, 0.5)); await p.waitForTimeout(40); await lift(4); await p.waitForTimeout(300); seen.push(Math.round((await st(['WP'])).WP)); }
    note(seen.join() === '0,1,2,0', `swap: the swap button cycled the guns ${seen.join(' -> ')}`);
    // a finger resting on it (jittering) is one press, not one per jitter
    await down(4, at(await box('.tbS>i'), 0.5, 0.5)); await hold(600, ['4']); await lift(4); await p.waitForTimeout(300);
    const w = Math.round((await st(['WP'])).WP); note(w === 1, `swap: a finger resting 0.6 s on it swapped once (gun ${w}, want 1)`);
    await down(4, at(await box('.tbS>i'), 0.5, 0.5)); await p.waitForTimeout(40); await lift(4); await p.waitForTimeout(300);
    await down(4, at(await box('.tbS>i'), 0.5, 0.5)); await p.waitForTimeout(40); await lift(4); await p.waitForTimeout(300); }
  // tools: the top bar (single taps)
  if (want('tools')) for (const k of [1, 2, 0]) { await tap(await tile(k)); await p.waitForTimeout(250); const w = Math.round((await st(['WP'])).WP); note(w === k, `tools: tile ${k} gives weapon ${w}`); }
  // reset (the start view, PT 0), then the fire button with the rift gun: the portal at the crosshair
  await tap(await tile(3)); await p.waitForTimeout(400); await settle();
  await tap(await tile(1)); await p.waitForTimeout(250);
  const A = await L.arena(t);
  if (want('fire')) { await down(3, at(BF, 0.5, 0.5)); await p.waitForTimeout(40); await lift(3); await p.waitForTimeout(400);
    const s = await st(['PAs', 'PAx', 'PAy', 'PAz']); const pr = await project([s.PAx, s.PAy, s.PAz]);
    // the crosshair (5 degrees down) meets the floor before the far wall
    const off = Math.hypot(pr[0] - A.cx, pr[1] - A.cy) / A.u;
    note(Math.round(s.PAs) === 1 && off < 15, `fire: the fire button opened portal A on surface ${Math.round(s.PAs)}, ${off.toFixed(1)} view px from the crosshair`); }
  // portal: taps on the left wall and the far wall
  for (const [vx, vy] of [[-330, -200], [200, -180], [300, -120]]) {
    if (!want('portal')) continue;
    const q = [A.cx + vx * A.u, A.cy + vy * A.u]; await tap(q); await p.waitForTimeout(400);
    const s = await st(['PAs', 'PAx', 'PAy', 'PAz', 'PBs', 'PBx', 'PBy', 'PBz', 'X0', 'Y0', 'Z0', 'yt', 'PT']); const pr = await project([s.PAx, s.PAy, s.PAz]);
    const off = Math.hypot(pr[0] - q[0], pr[1] - q[1]) / A.u;
    note(Math.round(s.PAs) > 0 && off < 25, `portal: tap at view (${vx}, ${vy}): surface ${Math.round(s.PAs)}, its centre ${off.toFixed(1)} view px from the tap` +
      (off < 25 ? '' : ` (A at ${[s.PAx, s.PAy, s.PAz].map(v => v.toFixed(1))}, B on ${Math.round(s.PBs)} at ${[s.PBx, s.PBy, s.PBz].map(v => v.toFixed(1))}; player ${[s.X0, s.Y0, s.Z0].map(v => v.toFixed(1))}, yaw ${s.yt.toFixed(3)}, pitch ${s.PT.toFixed(3)})`));
  }
  if (want('portal')) { const s0 = await st(['PAx', 'PAy', 'PAz']); await tap([A.cx - 60 * A.u, A.cy - 150 * A.u]); await p.waitForTimeout(400); const s1 = await st(['PAx', 'PAy', 'PAz']);
    note(Math.hypot(s1.PAx - s0.PAx, s1.PAy - s0.PAy, s1.PAz - s0.PAz) < 1, 'portal: a tap on the ledge places nothing'); }
  // tractor: tap a body, then tap elsewhere to launch it
  await tap(await tile(0)); await p.waitForTimeout(250);
  if (want('tractor')) { const N = info.bodies.length; const B = await st(Array.from({length: N}, (_, i) => ['X' + i, 'Y' + i, 'Z' + i]).flat());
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
  V.done();
})().catch(V.crash);
