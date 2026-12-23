// node tools/touch.js out/cascade.html [walk,apart,…]: the touch controls on a phone held sideways (pass/fail, exit 1 on a failure).
// Real touch input: CDP touch events on a touch-emulated mobile viewport go through Chromium's touch and gesture
// handling as on a phone. Every control has a finger of its own (src/sticks.py), so most checks hold other controls down too.
//   mode     a coarse pointer: --tm 1, the sticks and buttons shown, both discs in the middle and white, nothing pressed yet
//   walk     the left stick pushed up: the player walks forward; let go, the disc is back in the middle and the player stops
//   strafe   the same to the right
//   look     the right stick pushed right turns right, pushed up looks up; let go, it stops
//   still    a thumb pushed up that then sends nothing at all keeps walking, 3 s; lifted, it stops
//   dead     inside the dead zone the disc is white and nothing moves; just past it, gold and pushing
//   edge     a thumb that slides off its stick, right across the other one, keeps its own and moves no other; the disc
//            stops at the rim, in the thumb's direction
//   apart    two thumbs landing, moving and lifting in every order: in every frame each disc is where its own thumb is, or
//            on its way back, whatever the other does
//   ties     touches between two frames: one that lands and lifts leaves nothing pushed; one that lifts and lands again
//            goes on as it moves
//   palm     a second finger on a stick in use changes nothing, landing, moving or lifting
//            ... nor does one that rests where there is no control (a black bar), there before the thumbs land
//   swap     the swap button cycles the guns, both sticks held; resting on it presses once; taps between two frames count
//   tools    a tap on the top bar's tiles picks the gun, a stick held; swap or another tile right after it counts too
//   fire     the fire button opens a portal at the crosshair, both sticks held; the sticks keep their push
//   portal   a tap on a wall opens the portal where it was tapped (three places), a stick held; one on a platform doesn't
//   aim      the aim stays with the last press: the tapped point, and the centre again after fire
//   tractor  a tap on a body picks it up, a tap elsewhere launches it, a stick held
//   quality  a tap on the quality picker picks that preset and fires nothing (no thumb down: it's radio buttons, a gesture's click)
//   layout   phones of many sizes, held upright and sideways, with an address bar and without: everything drawn is on the
//            screen, and a finger in its middle or near its edges hits it and nothing else (the quality picker too)
//   addressbar  with the bar showing, sideways, the picture is taller than the page (100vh counts the bar): taps still land where
//            they're made, on the view and on the tiles
// On frames it issues itself, each check on a page of its own, several at once (../shared/README.md#checks-on-issued-frames);
// PUMP=0: in real time, one after another on one page.
const L = require('./lib.js'), FRAMES = L.onFrames();
const V = require('../../shared/js/verdict.js')();
const NAMES = ['mode', 'walk', 'strafe', 'look', 'still', 'dead', 'edge', 'apart', 'ties', 'palm', 'swap', 'tools', 'fire', 'portal', 'aim', 'tractor', 'quality', 'layout', 'addressbar'];
// the sticks' sizes (sticks.py), px from the middle: the dead zone, full push, the disc's travel, where a finger may land
const DEAD = 8, FULL = 58, REACH = 64, HIT = 108;
const {PHONE_LANDSCAPE: PAGE} = require('../../shared/js/touch.js');
const ONLY = process.argv[3] ? process.argv[3].split(',') : NAMES;     // (the checks to run: all)
const FILE = process.argv[2] || 'out/cascade.html';
const note = (name, ok, msg) => V.ok(name, ok, msg);
// the checks that want() names, on one page
async function controls(want) {
  const t = await L.open(FILE, {page: PAGE});
  const {p, cdp, info} = t; const c = info.consts;
  // the fingers: pts[id] = [x, y]. touch(type, ids): an event about these fingers only, as a phone sends (touchEnd names
  // the ones that lifted); sent together without waiting, several fall between two frames
  const pts = {};
  const touch = (type, ...ids) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: ids.map(id => ({x: pts[id][0], y: pts[id][1], id: +id}))});
  const down = async (id, q) => { pts[id] = q; await touch('touchStart', ...Object.keys(pts)); };
  const to = async (id, q) => { pts[id] = q; await touch('touchMove', ...Object.keys(pts)); };
  const lift = async id => { await touch('touchEnd', id); delete pts[id]; };
  const frames = n => p.evaluate(n => new Promise(r => { let k = 0; (function f() { if (++k > n) r(); else requestAnimationFrame(f); })(); }), n);
  // finger id from where it is by (dx, dy), over n events a frame apart
  const slide = async (id, dx, dy, n = 6) => { const [x, y] = pts[id]; for (let k = 1; k <= n; k++) { await to(id, [x + dx * k / n, y + dy * k / n]); await frames(1); } };
  const tap = async (q, id = 9) => { await down(id, q); await frames(3); await lift(id); await frames(3); };
  const st = n => L.state(p, n);
  const mid = sel => p.evaluate(s => { const b = document.querySelector(s).getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }, sel);
  const A = await mid('.skA .skb'), B = await mid('.skB .skb'), BF = await mid('.tbF'), BS = await mid('.tbS');
  const off = (o, x, y) => [o[0] + x, o[1] + y];
  // a stick: where its disc is drawn, px from the pad's middle, and whether it's gold (its rim too); where it's told to be (x, y)
  const stick = P => p.evaluate(P => { const s = document.querySelector('.sk' + P), g = getComputedStyle(s), d = s.querySelector('.skd');
    const a = document.querySelector(`.sk${P} .skb`).getBoundingClientRect(), b = d.getBoundingClientRect();
    return {dx: b.left + b.width / 2 - a.left - a.width / 2, dy: b.top + b.height / 2 - a.top - a.height / 2, gold: +g.getPropertyValue('--sko') > .5, x: +g.getPropertyValue('--skx'), y: +g.getPropertyValue('--sky')}; }, P);
  const say = s => `(${s.dx.toFixed(1)}, ${s.dy.toFixed(1)}) ${s.gold ? 'gold' : 'white'}`;
  const near = (s, x, y, e = 2) => Math.abs(s.dx - x) < e && Math.abs(s.dy - y) < e;
  const home = async P => { for (let k = 0; k < 40; k++) { const s = await stick(P); if (near(s, 0, 0, 0.5)) return s; await frames(2); } return stick(P); };     // (sprung back: ~0.2 s)
  // the physics' speed against real time (as smoke.js): two steps of 1/RATE s a frame at most (lib.js rateOf), so on
  // a loaded machine (under 30 fps) it runs slow; the speed checks scale their thresholds by it, measured over the hold
  const fr = () => p.evaluate(() => [window.NF, performance.now()]);
  const kOf = (a, b) => Math.min(1, 2 * (b[0] - a[0]) / ((b[1] - a[1]) / 1000) / L.rateOf(t));
  const settle = async () => { for (let k = 0; k < 30; k++) { const a = await st(['X0', 'Y0', 'Z0', 'PT']); await p.waitForTimeout(150); const b = await st(['X0', 'Y0', 'Z0', 'PT']);
    if (Math.hypot(a.X0 - b.X0, a.Y0 - b.Y0, a.Z0 - b.Z0) < 0.5 && Math.abs(a.PT - b.PT) < 0.002) return; } };
  const moved = async ms => { const a = await st(['X0', 'Z0', 'YT', 'PT']); await p.waitForTimeout(ms); const b = await st(['X0', 'Z0', 'YT', 'PT']); return [Math.hypot(b.X0 - a.X0, b.Z0 - a.Z0), dyaw(a.YT, b.YT), b.PT - a.PT]; };
  // forward and to the right of where the player faced, from a to b
  const fwd = (s0, a, b) => [(b.X0 - a.X0) * Math.sin(s0.yt) - (b.Z0 - a.Z0) * Math.cos(s0.yt), (b.X0 - a.X0) * Math.cos(s0.yt) + (b.Z0 - a.Z0) * Math.sin(s0.yt)];
  const dyaw = (a, b) => ((b - a) % (2 * Math.PI) + 3 * Math.PI) % (2 * Math.PI) - Math.PI;     // YT wraps at 2 pi
  // world point -> page px in touch mode (yaw yt, pitch PT, no roll)
  const project = async pt => {
    const s = await st(['X0', 'Y0', 'Z0', 'yt', 'PT']); const R = await L.arena(t);
    const r = [pt[0] - s.X0, pt[1] - (s.Y0 - c.EYE), pt[2] - s.Z0];
    const cy = Math.cos(s.yt), sy = Math.sin(s.yt), cp = Math.cos(s.PT), sp = Math.sin(s.PT);
    const x1 = r[0] * cy + r[2] * sy, z1 = -r[0] * sy + r[2] * cy, y2 = r[1] * cp - z1 * sp, z2 = r[1] * sp + z1 * cp;
    return [R.cx + x1 * c.PERSP / -z2 * R.u, R.cy + y2 * c.PERSP / -z2 * R.u, z2 < 0];
  };
  const tile = k => mid('#tq' + (k < 3 ? k : 'r'));
  const reset = async () => { await tap(await tile(3)); await p.waitForTimeout(400); await settle(); };
  const gun = async () => Math.round((await st(['WP'])).WP);
  await p.evaluate(() => { window.NF = 0; (function f() { NF++; requestAnimationFrame(f); })(); });
  await p.waitForTimeout(1500); await settle();
  const R = await L.arena(t);

  if (want('mode')) {
    const m = await p.evaluate(() => [getComputedStyle(document.getElementById('app')).getPropertyValue('--tm').trim(), scrollX, scrollY,
      ...['.skA', '.skB', '.tbF', '.tbS', '.vs', '.xh'].map(s => getComputedStyle(document.querySelector(s)).display)]);
    const a = await stick('A'), b = await stick('B'), s = await st(['Z0', 'Y0', 'WP', 'GI', 'PAs', 'PBs']);
    note('mode', m[0] === '1' && m.slice(3).every(d => d === 'block') && !m[1] && !m[2], `--tm ${m[0]}, the controls ${m.slice(3).join(' ')}, the page scrolled by ${m[1]}, ${m[2]}`);
    note('mode', near(a, 0, 0, 0.1) && near(b, 0, 0, 0.1) && !a.gold && !b.gold, `before any touch the discs are at ${say(a)} and ${say(b)}`);
    note('mode', Math.abs(s.Z0 - 380) < 1 && Math.abs(s.Y0 + 22) < 1 && ['WP', 'GI', 'PAs', 'PBs'].every(n => Math.round(s[n]) === 0),
      `nothing happened before any touch (z ${s.Z0.toFixed(1)}, y ${s.Y0.toFixed(1)}, gun ${Math.round(s.WP)}, holding ${Math.round(s.GI)}, portals on ${Math.round(s.PAs)} and ${Math.round(s.PBs)})`);
    // no gesture starts under a thumb, whichever way it goes: one would take every finger's touches (touchcancel)
    await p.evaluate(() => { window.TC = 0; for (const n of ['touchcancel', 'pointercancel']) addEventListener(n, () => TC++, {capture: true, passive: true}); });
    await down(1, A); await down(2, B); await slide(1, 5, -70, 10); await slide(2, 90, 3, 10); await slide(1, -60, 60, 10); await lift(1); await lift(2);
    const tc = await p.evaluate(() => TC); note('mode', !tc, `thumbs dragged up, sideways and down: ${tc} touches or pointers cancelled`); await home('A'); await home('B'); await settle();
  }
  // walk and strafe: pushed for 1 s, then let go
  for (const [name, x, y, ax] of [['walk', 0, -60, 0], ['strafe', 60, 0, 1]]) {
    if (!want(name)) continue;
    await reset(); const s0 = await st(['yt']); await down(1, A); await slide(1, x, y); await p.waitForTimeout(200);
    const a = await st(['X0', 'Z0']), f0 = await fr(); await p.waitForTimeout(1000); const b = await st(['X0', 'Z0']), k = kOf(f0, await fr()), w = await stick('A');
    await lift(1); const h = await home('A'); await p.waitForTimeout(500); const [still] = await moved(300), d = fwd(s0, a, b);
    note(name, d[ax] > 90 * k && Math.abs(d[1 - ax]) < 20, `${d[0].toFixed(0)} forward, ${d[1].toFixed(0)} right in 1 s (want ${(90 * k).toFixed(0)}: physics at ${k.toFixed(2)}x)`);
    note(name, near(w, x, y) && w.gold, `the disc at ${say(w)}, the thumb at (${x}, ${y})`);
    note(name, near(h, 0, 0, 0.5) && !h.gold && still < 3, `let go: the disc back at ${say(h)}, the player stopped (${still.toFixed(1)} in 300 ms)`);
  }
  if (want('look')) {
    await reset(); await down(2, B); await slide(2, 60, 0); await p.waitForTimeout(100); const a = await st(['YT']), f0 = await fr(); await p.waitForTimeout(800); const b = await st(['YT']), k = kOf(f0, await fr());
    await lift(2); await home('B'); await p.waitForTimeout(100); const [, rest] = await moved(300), turned = (dyaw(a.YT, b.YT) + 2 * Math.PI) % (2 * Math.PI);     // (2.8 rad/s: past pi it wraps)
    note('look', turned > 0.8 * 0.8 * 2.8 * k, `pushed right it turned ${turned.toFixed(2)} rad in 0.8 s (physics at ${k.toFixed(2)}x)`);
    note('look', Math.abs(rest) < 0.001, `let go, the turning stopped (${rest.toFixed(4)} rad in 0.3 s)`);
    const p0 = (await st(['PT'])).PT; await down(2, B); await slide(2, 0, -60); await p.waitForTimeout(300); const p1 = (await st(['PT'])).PT;
    note('look', p1 - p0 > 0.2 * k, `pushed up it looked up ${(p1 - p0).toFixed(2)} rad`);
    // the camera follows the pitch every frame (an eased .look retargeted every frame stayed put and jittered on a phone)
    await slide(2, 0, 120);
    const lag = await p.evaluate(async () => { const lk = document.querySelector('.look'), ls = getComputedStyle(document.getElementById('LS')); let worst = 0;
      for (let k = 0; k < 20; k++) { await new Promise(r => requestAnimationFrame(r)); const m = new DOMMatrix(getComputedStyle(lk).transform);
        worst = Math.max(worst, Math.abs(Math.atan2(m.m23, m.m22) - parseFloat(ls.getPropertyValue('--PT')))); }
      return worst; });
    await lift(2); note('look', lag < 0.05, `the camera's pitch follows the pitch register every frame (worst gap ${lag.toFixed(3)} rad over 20 frames)`); await home('B');
  }
  // still: no events for 3 s (a long press); the player walks up to a wall and turns, so what's checked is the push itself
  if (want('still')) {
    await reset(); await down(1, off(A, 0, -20)); await slide(1, 0, -30); const s0 = await stick('A'), w0 = await moved(300); const bad = []; let n = 0;
    await down(2, off(B, 40, 0)); await frames(3); const t0 = L.now(t); while (L.now(t) - t0 < 3000) { const a = await stick('A'), b = await stick('B'); n++; if (!near(a, 0, -50) || !near(b, 40, 0)) bad.push(`${n}: ${say(a)}, ${say(b)}`); await frames(3); }
    const [, turned] = await moved(200); await lift(1); await lift(2); await home('A'); await p.waitForTimeout(500); const w1 = await moved(300);
    note('still', near(s0, 0, -50) && !bad.length && w0[0] > 5 && turned > 0.05 && w1[0] < 3 && Math.abs(w1[1]) < 0.001, `two thumbs that sent nothing for 3 s: off their place in ${bad.length} of ${n} looks${bad.length ? ` (${bad.slice(0, 3).join('; ')})` : ''}; walked ${w0[0].toFixed(0)} in 0.3 s at first, still turning after (${turned.toFixed(2)} rad in 0.2 s); lifted, ${w1[0].toFixed(1)} and ${w1[1].toFixed(3)}`);
  }
  if (want('dead')) {
    await reset(); const res = []; let bad = false; await down(2, off(B, 40, 0));
    for (const [x, gold] of [[DEAD - 2, false], [DEAD + 2, true]]) { await to(2, off(B, x, 0)); await frames(4); const s = await stick('B'), [, turned] = await moved(300);
      res.push(`${say(s)} turned ${turned.toFixed(3)} rad`); if (s.gold !== gold || (turned > 0.001) !== gold || !near(s, x, 0)) bad = true; }
    await lift(2); note('dead', !bad, `2 px inside the dead zone and 2 px outside: ${res.join('; ')} in 0.3 s`);
  }
  if (want('edge')) {
    await reset(); await down(1, off(A, 0, -40)); await frames(3); const a0 = await st(['YT', 'PT']);
    // the left thumb slides over to the right stick's middle: its disc at the rim, to the right; the right stick doesn't move
    await slide(1, B[0] - A[0], 40, 20); const far = await stick('A'), other = await stick('B'), a1 = await st(['YT', 'PT']);
    await to(1, off(A, 200, -200)); await frames(3); const diag = await stick('A'), r = REACH / Math.SQRT2; await lift(1); const h = await home('A');
    note('edge', near(far, REACH, 0) && far.gold && near(other, 0, 0, 0.1) && !other.gold && Math.abs(dyaw(a0.YT, a1.YT)) < 1e-4 && Math.abs(a1.PT - a0.PT) < 1e-4,
      `the left thumb slid across to the right stick's middle: its disc at ${say(far)}, the right one at ${say(other)}, turned ${dyaw(a0.YT, a1.YT).toFixed(4)}`);
    note('edge', near(diag, r, -r), `a thumb 200 px up and right: the disc at ${say(diag)}, want (${r.toFixed(1)}, ${-r.toFixed(1)})`);
    note('edge', near(h, 0, 0, 0.5), `let go out there: back at ${say(h)}`);
  }
  // apart: every frame sampled in the page: where each disc is told to be (x, y: 0 let go) against its own thumb's place
  if (want('apart')) {
    await reset(); await p.evaluate(() => { const g = ['A', 'B'].map(P => getComputedStyle(document.querySelector('.sk' + P))); window.SM = [];
      (function f() { SM.push(g.flatMap(c => [+c.getPropertyValue('--skx'), +c.getPropertyValue('--sky')])); if (SM.length < 1e5) window.SMF = requestAnimationFrame(f); })(); });
    const cut = () => p.evaluate(() => SM.splice(0)), say2 = q => q.map(v => v.toFixed(1)).join(','), res = []; let n = 0;
    const is = (q, w) => w ? Math.hypot(q[0] - w[0], q[1] - w[1]) < 2 : Math.hypot(...q) < 0.01;     // (w: the thumb's place, null: none)
    // do `act`; then the acting stick must reach `next`, going through nothing but its last place and its next (and, moving, the
    // places between), and the other must stay at its own in every frame
    const step = async (what, P, next, act) => { const O = P === 'A' ? 'B' : 'A', o = at[O], was = at[P]; await frames(2); await cut(); await act(); await frames(6); at[P] = next; const s = await cut(); n += s.length;
      const mine = s.map(q => q.slice(P === 'A' ? 0 : 2).slice(0, 2)), others = s.map(q => q.slice(P === 'A' ? 2 : 0).slice(0, 2));
      const jump = others.find(q => !is(q, o)), wrong = mine.find(q => !is(q, was) && !is(q, next) && !(was && next && Math.hypot(q[0] - was[0], q[1] - was[1]) + Math.hypot(q[0] - next[0], q[1] - next[1]) < Math.hypot(was[0] - next[0], was[1] - next[1]) + 3));
      if (jump) res.push(`${what}: stick ${O} went to ${say2(jump)}`); if (wrong) res.push(`${what}: stick ${P} passed ${say2(wrong)}`); if (!is(mine[mine.length - 1], next)) res.push(`${what}: stick ${P} ended at ${say2(mine[mine.length - 1])}`); };
    const at = {A: null, B: null}, o = {A, B}, id = {A: 1, B: 2};
    const land = (P, x, y) => step(`${P} lands`, P, [x, y], () => down(id[P], off(o[P], x, y))), go = (P, x, y) => step(`${P} moves`, P, [x, y], () => slide(id[P], x - at[P][0], y - at[P][1])), leave = P => step(`${P} lifts`, P, null, () => lift(id[P]));
    await land('A', 0, -45); await land('B', 30, 10); await go('B', -40, 20); await leave('B'); await land('B', 50, 0); await leave('A'); await go('B', 0, -30); await land('A', -30, 30); await go('A', 45, 0); await leave('A'); await leave('B');
    await land('B', -20, -20); await land('A', 20, 20); await go('A', -50, 0); await leave('B'); await go('A', 0, 50); await land('B', 0, 60); await leave('B'); await land('B', 60, 0); await leave('A'); await land('A', 0, -60); await leave('A'); await leave('B');
    await p.evaluate(() => cancelAnimationFrame(SMF)); note('apart', !res.length, `24 landings, moves and lifts of two thumbs, ${n} frames${res.length ? ': ' + res.join('; ') : ': each disc with its own thumb in every one'}`);
  }
  if (want('ties')) {
    await reset(); const bad = [];
    // land and lift between two frames
    for (let k = 0; k < 10; k++) { const P = 'AB'[k % 2]; pts[1] = off({A, B}[P], 30, -30); await Promise.all([touch('touchStart', 1), touch('touchEnd', 1)]); delete pts[1]; await frames(5); const s = await stick(P); if (Math.hypot(s.x, s.y) > 0.01) bad.push(`tap ${k}: ${s.x.toFixed(1)}, ${s.y.toFixed(1)}`); }
    note('ties', !bad.length, `10 taps that landed and lifted between two frames: ${bad.length ? bad.join('; ') : 'no push left'}`);
    // a contact that flickers: up and down again between two frames, near the same place, then nothing: the push goes on (3 times)
    await down(1, off(A, 0, -40)); await down(2, off(B, 20, 0)); await frames(4); const res = [];
    for (let k = 1; k <= 3; k++) { const again = [touch('touchEnd', 1)]; pts[1] = off(A, 10 * k, -40); again.push(touch('touchStart', 1, 2)); await Promise.all(again); await frames(4); const s = await stick('A'), b = await stick('B'); if (!near(s, 10 * k, -40) || !near(b, 20, 0)) res.push(`${k}: ${say(s)}, the other ${say(b)}`); }
    // up, down and up: it's up; down, up and down: it's down once it moves
    await Promise.all([touch('touchEnd', 1), touch('touchStart', 1, 2), touch('touchEnd', 1)]); await frames(4); const u = await stick('A'); if (Math.hypot(u.x, u.y) > 0.01) res.push(`up, down, up: ${say(u)}`);
    await Promise.all([touch('touchStart', 1, 2), touch('touchEnd', 1), touch('touchStart', 1, 2)]); await slide(1, -30, 0, 4); await frames(3); const d = await stick('A'); if (!near(d, 0, -40)) res.push(`down, up, down, then moved: ${say(d)}`);
    await lift(1); await lift(2); await frames(4); const e = await stick('A'); if (Math.hypot(e.x, e.y) > 0.01) res.push(`lifted: ${e.x.toFixed(1)}, ${e.y.toFixed(1)}`);
    note('ties', !res.length, `contacts that flicker between two frames, the other stick held: ${res.length ? res.join('; ') : 'the push goes on, and ends with the last lift'}`);
  }
  if (want('palm')) {
    await reset(); await down(1, off(A, 0, -45)); await frames(4); const res = []; const chk = async (what, x, y) => { await frames(4); const s = await stick('A'); if (!near(s, x, y)) res.push(`${what}: ${say(s)}`); };
    await down(5, off(A, 60, 60)); await chk('the second landed', 0, -45); await slide(1, 30, 0); await chk('the thumb moved', 30, -45); await slide(5, -40, 10); await chk('the second moved', 30, -45);
    await lift(5); await chk('the second lifted', 30, -45); await slide(1, -60, 0); await chk('the thumb moved on', -30, -45); await lift(1); await frames(4); const e = await stick('A'); if (Math.hypot(e.x, e.y) > 0.01) res.push(`lifted: ${e.x}, ${e.y}`);
    note('palm', !res.length, `a second finger on the stick in use: ${res.length ? res.join('; ') : 'the thumb kept it, landing, moving and lifting'}`);
    const rest = [40, 40], at = await p.evaluate(q => document.elementFromPoint(...q).id, rest), out = at ? [`a control (${at}) at ${rest}`] : [];
    const both = async (what, a, b) => { await frames(4); const u = await stick('A'), v = await stick('B'); if (!near(u, ...a) || !near(v, ...b)) out.push(`${what}: ${say(u)}, ${say(v)}`); };
    await down(6, rest); await down(1, off(A, 0, -45)); await down(2, off(B, 30, 0)); await both('the thumbs landed', [0, -45], [30, 0]); await slide(6, 20, 10); await slide(1, 30, 0); await both('it and the left thumb moved', [30, -45], [30, 0]);
    await lift(6); await both('it lifted', [30, -45], [30, 0]); await down(6, rest); await lift(1); await home('A'); await both('it landed again, the left thumb lifted', [0, 0], [30, 0]); await lift(2); await lift(6);
    note('palm', !out.length, `a finger resting on a black bar, there first: ${out.length ? out.join('; ') : 'both thumbs worked as without it'}`);
  }
  // both sticks held inside their dead zones' edge or pushed: what the buttons do must not depend on them
  const thumbs = async () => { await down(1, off(A, 0, 45)); await down(2, off(B, 5, 0)); await frames(4); };
  const kept = async () => { const a = await stick('A'), b = await stick('B'); return near(a, 0, 45) && near(b, 5, 0) ? '' : `; the sticks moved to ${say(a)}, ${say(b)}`; };
  const off2 = async () => { await lift(1); await lift(2); await home('A'); };
  if (want('swap')) {
    await reset(); while (await gun()) await tap(await tile(0)); await thumbs(); const seen = [0];
    for (let k = 0; k < 3; k++) { await tap(BS, 4); await frames(4); seen.push(await gun()); }
    const k1 = await kept(); note('swap', seen.join() === '0,1,2,0' && !k1, `both sticks held, swap cycled the guns ${seen.join(' -> ')}${k1}`);
    await down(4, BS); for (let k = 0; k < 30; k++) { await to(4, off(BS, k % 3, k % 2)); await frames(1); } await lift(4); await frames(4); const w = await gun(); note('swap', w === 1, `a finger resting on it 30 frames swapped once (gun ${w}, want 1)`);
    pts[4] = BS; for (let k = 0; k < 7; k++) { await Promise.all([touch('touchStart', ...Object.keys(pts)), touch('touchEnd', 4)]); await frames(3); } delete pts[4]; await frames(4); const w7 = await gun();
    note('swap', w7 === (w + 7) % 3, `7 taps that landed and lifted between two frames: gun ${w} -> ${w7}, want ${(w + 7) % 3}`); await off2();
  }
  if (want('tools')) { await reset(); await thumbs(); const seen = []; for (const k of [1, 2, 0]) { await tap(await tile(k)); await frames(4); seen.push(await gun()); } const k1 = await kept(); await off2();
    note('tools', seen.join() === '1,2,0' && !k1, `both sticks held, tiles 1, 2, 0 gave guns ${seen.join(', ')}${k1}`);
    // (a tile's press lasts a while past the lift, for a slow page to see it: the next press must not wait for that)
    const fast = []; for (const [first, then, want] of [[1, BS, 2], [2, await tile(0), 0], [2, await tile(1), 1], [1, BS, 2]]) { await tap(await tile(first)); await tap(then); await frames(30); fast.push([await gun(), want]); }
    note('tools', fast.every(([a, b]) => a === b), `tile 1 then swap, 2 then 0, 2 then 1, 1 then swap, each 50 ms after the other: guns ${fast.map(f => f[0]).join(', ')}, want ${fast.map(f => f[1]).join(', ')}`); }
  // fire, with the rift gun: the portal at the crosshair
  if (want('fire')) {
    await reset(); await tap(await tile(1)); await down(1, off(A, 0, 5)); await down(2, off(B, 5, 0)); await frames(4); await tap(BF, 4); await p.waitForTimeout(300); const a = await stick('A'), b = await stick('B'); await lift(1); await lift(2);
    const s = await st(['PAs', 'PAx', 'PAy', 'PAz']), pr = await project([s.PAx, s.PAy, s.PAz]), d = Math.hypot(pr[0] - R.cx, pr[1] - R.cy) / R.u;     // (5 degrees down: the floor before the far wall)
    note('fire', Math.round(s.PAs) === 1 && d < 15 && near(a, 0, 5) && near(b, 5, 0), `both sticks held, fire opened portal A on surface ${Math.round(s.PAs)}, ${d.toFixed(1)} view px from the crosshair; the sticks at ${say(a)}, ${say(b)}`);
  }
  if (want('portal')) {
    await reset(); await tap(await tile(1)); await down(1, off(A, 0, 5)); await frames(4);
    for (const [vx, vy] of [[-330, -200], [200, -180], [300, -120]]) {
      const q = [R.cx + vx * R.u, R.cy + vy * R.u]; await tap(q); await p.waitForTimeout(300);
      const s = await st(['PAs', 'PAx', 'PAy', 'PAz', 'PBs', 'X0', 'Y0', 'Z0', 'yt', 'PT', 'sx', 'sy']), pr = await project([s.PAx, s.PAy, s.PAz]), d = Math.hypot(pr[0] - q[0], pr[1] - q[1]) / R.u;
      note('portal', Math.round(s.PAs) > 0 && d < 25, `a stick held, a tap at view (${vx}, ${vy}) read (${s.sx.toFixed(1)}, ${s.sy.toFixed(1)}): portal A on surface ${Math.round(s.PAs)}, its centre ${d.toFixed(1)} view px from the tap`);
    }
    const s0 = await st(['PAx', 'PAy', 'PAz']); await tap([R.cx - 60 * R.u, R.cy - 150 * R.u]); await p.waitForTimeout(300); const s1 = await st(['PAx', 'PAy', 'PAz']); await lift(1);
    note('portal', Math.hypot(s1.PAx - s0.PAx, s1.PAy - s0.PAy, s1.PAz - s0.PAz) < 1, 'a tap on the ledge places nothing');
  }
  if (want('aim')) {
    await reset(); await tap(await tile(1)); const read = async () => { const s = await st(['sx', 'sy']); return [s.sx, s.sy]; }, res = [];
    for (const [vx, vy] of [[-200, -100], [150, 60], [-420, -60], [10, -180]]) { await tap([R.cx + vx * R.u, R.cy + vy * R.u]); const q = await read(); if (Math.hypot(q[0] - vx, q[1] - vy) > 3) res.push(`(${vx}, ${vy}) read ${q.map(v => v.toFixed(1))}`); }
    await frames(20); const q1 = await read(); await tap(BF, 4); const q2 = await read(); await tap([R.cx + 90 * R.u, R.cy - 60 * R.u]); const q3 = await read();
    if (Math.hypot(q1[0] - 10, q1[1] + 180) > 3) res.push(`later ${q1}`); if (Math.hypot(...q2) > 0.01) res.push(`after fire ${q2}`); if (Math.hypot(q3[0] - 90, q3[1] + 60) > 3) res.push(`tapped again ${q3}`);
    note('aim', !res.length, `4 taps, fire, a tap: ${res.length ? res.join('; ') : 'the aim within 3 view px of each tap and there after it, the centre after fire'}`);
  }
  if (want('tractor')) {
    await reset(); await tap(await tile(0)); await down(1, off(A, 0, 5)); await frames(4); const N = info.bodies.length; const Q = await st(Array.from({length: N}, (_, i) => ['X' + i, 'Y' + i, 'Z' + i]).flat()); let best = null;
    const over = q => Math.hypot(q[0] - A[0], q[1] - A[1]) < HIT || Math.hypot(q[0] - B[0], q[1] - B[1]) < HIT || [BF, BS].some(b => Math.hypot(q[0] - b[0], q[1] - b[1]) < 40);     // (under a control)
    for (let i = 1; i < N; i++) { const pr = await project([Q['X' + i], Q['Y' + i], Q['Z' + i]]), d = Math.hypot(Q['X' + i] - Q.X0, Q['Z' + i] - Q.Z0);
      if (pr[2] && pr[0] > R.left + 60 && pr[0] < R.left + R.u * c.VW - 100 && pr[1] > R.top + 70 && pr[1] < R.top + R.u * c.VH - 20 && !over(pr) && d < 700 && (!best || d < best.d)) best = {i, pr, d}; }
    if (!best) note('tractor', false, 'no body in view'); else {
      await tap(best.pr); await p.waitForTimeout(300); const g = Math.round((await st(['GI'])).GI); await tap([R.cx, R.cy - 80 * R.u]); await p.waitForTimeout(300); const g2 = Math.round((await st(['GI'])).GI);
      note('tractor', g === best.i + 1 && g2 === 0, `a stick held, a tap on body ${best.i} holds ${g - 1}; a second tap launches it (GI ${g2})`); }
    await lift(1);
  }
  if (want('quality')) {
    await reset(); const s0 = await st(['GI', 'GT', 'WP', 'PAs']), res = [];
    for (const q of ['qmin', 'qmed', 'qhi']) { await tap(await mid(`label[for=${q}]`)); await p.waitForTimeout(350); res.push([q, await p.evaluate(() => document.querySelector('input[name=q]:checked').id)]); }
    const s1 = await st(['GI', 'GT', 'WP', 'PAs']); note('quality', res.every(([a, b]) => a === b) && Object.keys(s0).every(k => s0[k] === s1[k]), `taps on ${res.map(r => r[0]).join(', ')} picked ${res.map(r => r[1]).join(', ')}; holding ${s1.GI}, gun ${s1.WP}, portal A on ${s1.PAs}`);
  }
  await t.b.close();
}
// on the screens phones leave a page. (This browser has no address bar: a copy of the page adds --bar to its 100vh)
async function screens(want) {
  const fs = require('fs'), copy = require('path').join(require('os').tmpdir(), `touch-layout-${process.pid}-${ONLY.findIndex(want)}.html`);
  fs.writeFileSync(copy, fs.readFileSync(FILE, 'utf8').replace(/100vh/g, '(100vh + var(--bar, 0px))'));
  const u = await L.open(copy, {page: {...PAGE, viewport: {width: 844, height: 334}}}), c = u.info.consts; fs.unlinkSync(copy);
  const size = async (width, height, bar) => { await u.p.setViewportSize({width, height}); await u.p.evaluate(b => document.documentElement.style.setProperty('--bar', b + 'px'), bar); await u.p.waitForTimeout(100); };
  if (want('layout')) {
    // (width, height, address bar; 640 x 200 is the Android emulator's: Chromium with a toolbar at the bottom too)
    const sizes = [[360, 740, 0], [412, 915, 0], [320, 568, 0], [412, 835, 56], [360, 700, 56], [320, 488, 56],
      [740, 360, 0], [667, 375, 0], [568, 320, 0], [915, 332, 56], [851, 313, 56], [780, 280, 56], [667, 295, 56], [640, 280, 56], [640, 200, 136], [1280, 680, 56]], res = [];
    const drawn = {'.tbF': 'pF', '.tbS': 'pS', '.skA .skd': 'pA', '.skB .skd': 'pB', '.wp0': 'tq0', '.wp1': 'tq1', '.wp2': 'tq2', '.wpr': 'tqr', ...Object.fromEntries(['qmin', 'qlo', 'qmed', 'qhi'].map(q => [`label[for=${q}]`, q]))};
    for (const [w, h, bar] of sizes) { await size(w, h, bar);
      const bad = await u.p.evaluate(drawn => { const out = [], name = e => !e ? 'nothing' : e.htmlFor || e.id || e.className || e.tagName;
        for (const [sel, id] of Object.entries(drawn)) { const b = document.querySelector(sel).getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2, dx = b.width * .35, dy = b.height * .35;
          const wrong = [[x, y], [x - dx, y], [x + dx, y], [x, y - dy], [x, y + dy]].map(q => name(document.elementFromPoint(...q))).filter(n => n !== id);
          if (wrong.length) out.push(`${wrong.length} of 5 fingers on ${id} hit ${[...new Set(wrong)].join(', ')}`); else if (b.left < 0 || b.top < 0 || b.right > innerWidth || b.bottom > innerHeight) out.push(`${id} partly off the screen`); }
        return out; }, drawn);
      if (bad.length) res.push(`${w}x${h}${bar ? ' + a bar of ' + bar : ''}: ${bad.join('; ')}`); }
    note('layout', !res.length, `${sizes.length} screens from 320x488 to 1280x680: ${res.length ? res.join(' | ') : 'fire, swap, both discs, the tiles and the quality picker each on the screen and hit where they are drawn'}`);
  }
  if (want('addressbar')) {
    await size(844, 334, 56); const res = [], box = sel => u.p.evaluate(sel => { const b = document.querySelector(sel).getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; }, sel);
    const touchAt = async (x, y) => { await u.cdp.send('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [{x, y, id: 1}]}); await u.p.waitForTimeout(120); await u.cdp.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []}); await u.p.waitForTimeout(300); };
    const pic = await box('.arena'), view = await box('.vs'), T1 = await box('.wp1'), k = (pic[2] - pic[0]) / c.VW; if (!(pic[3] > 334 + 20)) res.push(`the picture isn't taller than the page (${pic[3]}): nothing tested`);
    if (!pic.every((v, i) => Math.abs(v - view[i]) < 0.5)) res.push(`the picture is at ${pic.map(Math.round)}, its sensors at ${view.map(Math.round)}`);
    await touchAt((T1[0] + T1[2]) / 2, T1[3] - 3); const g = Math.round((await L.state(u.p, ['WP'])).WP); if (g !== 1) res.push(`a tap low on tile 1 gave gun ${g}`);
    await touchAt((pic[0] + pic[2]) / 2 + 100 * k, (pic[1] + pic[3]) / 2 - 60 * k); const q = await L.state(u.p, ['sx', 'sy']); if (!(Math.hypot(q.sx - 100, q.sy + 60) < 3)) res.push(`a tap at view (100, -60) read (${q.sx.toFixed(1)}, ${q.sy.toFixed(1)})`);
    note('addressbar', !res.length, `the picture ${Math.round(pic[3])} px high on a page of 334: ${res.length ? res.join('; ') : `its sensors lie on it; a tap low on tile 1 gave gun ${g}, one at view (100, -60) read (${q.sx.toFixed(1)}, ${q.sy.toFixed(1)})`}`);
  }
  await u.b.close();
}
(async () => {
  for (const n of ONLY) if (!NAMES.includes(n)) note(n, false, 'no such check');
  const names = NAMES.filter(n => ONLY.includes(n)), screen = n => ['layout', 'addressbar'].includes(n);
  const parts = FRAMES ? names.map(n => [n]) : [names.filter(n => !screen(n)), names.filter(screen)].filter(p => p.length);
  await V.run(parts, p => L.own(() => (screen(p[0]) ? screens : controls)(n => p.includes(n))
    .catch(e => note(p.join(), false, `harness error: ${String(e && e.message || e).split('\n')[0]}`))), L.JOBS());
  V.done();
})().catch(V.crash);
