// carry.js page.html [carry|reach|back|launch|all]: the tractor and the portals (harness only). Portal A is on the left wall
// (x -560, z 40), B on the back wall (x 260); the player starts at -300,40 facing A.
//   carry: box 4 sits between the player and A; pick it, walk into A: the box must go through first (GT 1: held through
//          A, near B), then the player, and the box is in front of the player again (GT 0), still held.
//   reach: box 4 sits in front of B; click where it shows in A's window: it must be picked (GT 1), come back out of A
//          (GT 0) and hang in front of the player, held.
//   back:  as carry, but once the box is through A the player backs off (down arrow): the box must come back out of A
//          (GT 0), held, on the player's side of A.
//   launch: as carry, but once the box is through A, a click launches it: out of B into the room (+z), let go (GI 0).
// Prints every 4th sample (one each 50 ms or more) and PASS/FAIL per scenario; screenshots in out/carry-*.png. Walks and
// samples until the scenario is done and the scene settled (up to 60 s), so a slow page gets the time it needs.
const V = require('../../shared/js/verdict.js')();
const L = require('./lib.js');
const r1 = v => Math.round(v * 10) / 10;
const NM = ['X0', 'Y0', 'Z0', 'X4', 'Y4', 'Z4', 'VX4', 'VY4', 'VZ4', 'GI', 'GT', 'PAx', 'PAy', 'PAz', 'PBx', 'PBy', 'PBz',
            ...['A', 'B'].flatMap(P => ['t', 'b', 'n'].flatMap(v => ['x', 'y', 'z'].map(c => P + v + c)))];
// a point carried through portal P to Q (the teleport's map)
function pmap(s, P, Q, p) {
  const v = (X, w) => [s[X + w + 'x'], s[X + w + 'y'], s[X + w + 'z']], c = X => [s[`P${X}x`], s[`P${X}y`], s[`P${X}z`]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const rel = p.map((x, k) => x - c(P)[k]);
  const [a, b, cc] = ['t', 'b', 'n'].map(w => dot(rel, v(P, w)));
  return [0, 1, 2].map(k => c(Q)[k] - a * v(Q, 't')[k] + b * v(Q, 'b')[k] - cc * v(Q, 'n')[k]);
}
async function scenario(src, which, box) {
  const t = await L.openAt(src, {...L.TWO, ix0: -300, iz0: 40, iYT: -Math.PI / 2, ix4: box[0], iz4: box[1]});
  await t.p.waitForTimeout(1500);
  let s = await L.state(t.p, NM);
  const show = (k, s) => console.log(`${which} ${String(k).padStart(3)} GI ${r1(s.GI)} GT ${r1(s.GT)} | player ${[s.X0, s.Y0, s.Z0].map(r1).join(',')} | box ${[s.X4, s.Y4, s.Z4].map(r1).join(',')}`);
  show('start', s);
  const target = which !== 'reach' ? [s.X4, s.Y4, s.Z4] : pmap(s, 'B', 'A', [s.X4, s.Y4, s.Z4]);
  const [x, y] = await L.aim(t, target);
  const log = [];
  const clicked = L.click(t, x, y);
  // The walk, the backing off and the sampling run until what they wait for happens (or 30 s), not for a fixed time: on a
  // loaded machine (load 11+) the page runs at a few frames a second, and a 6 s walk ended before the player reached A
  // (it stood 89 short with the box through: a FAIL that said nothing about carrying)
  let ctl = {stop: false}, walk = null, walking = false;
  if (which !== 'reach') walk = clicked.then(() => t.p.waitForTimeout(500)).then(() => { walking = true; return L.hold(t, 'ArrowUp', 30000, {ctl, rate: 10}); })     // (rate 10: see smoke.js)
    .then(() => { walking = false; });
  let shot = 0, acted = null, actDone = false, bctl = {stop: false}, vz = 0;
  const t0 = Date.now();
  // settled: nothing left to do, and GT and the box unchanged over the last 20 samples (1 s or more)
  const settled = k => k >= 40 && !walking && (!acted || actDone) && log.slice(-20).every(q => Math.round(q.GT) === Math.round(s.GT) &&
    Math.hypot(q.X4 - s.X4, q.Y4 - s.Y4, q.Z4 - s.Z4) < 2);
  for (let k = 0; Date.now() - t0 < 60000; k++) {
    s = await L.state(t.p, NM);
    log.push(s);
    if (k % 4 === 0 || process.env.ALL) show(k, s);
    if (shot < 3 && (k === 8 || k === 40 || k === 80)) await t.p.screenshot({path: `out/carry-${which}-${shot++}.png`});
    // stop walking once the player has come out of B (it's past the back wall's portal, facing +z)
    if (walk && s.Z0 < -400) ctl.stop = true;
    // back, launch: let go of the key at x -400: the walk stops 60-100 on, at -460 to -500, where the box held 136 ahead is
    // through A (at x -560) and the player isn't. Let go only once the box was seen through (the player then at -450 to
    // -500), a stop that long took the player after it: 1 try in 5 at RATE 60, 6 in 7 at RATE 30
    if ((which === 'back' || which === 'launch') && s.X0 < -400) ctl.stop = true;
    // back, launch: once the box is held through A, stop walking and back off (until the box is back out of A), or launch it
    if ((which === 'back' || which === 'launch') && !acted && Math.round(s.GT) === 1) {
      ctl.stop = true; await walk; await t.p.waitForTimeout(150);
      await t.p.screenshot({path: `out/carry-${which}-through.png`});
      acted = (which === 'back' ? L.hold(t, 'ArrowDown', 30000, {ctl: bctl}) : L.click(t, x, y)).then(() => { actDone = true; });
    }
    if (which === 'back' && acted && Math.round(s.GT) === 0 && !bctl.at) bctl.at = Date.now();
    if (bctl.at && Date.now() - bctl.at > 300) bctl.stop = true;     // (back out of A: 0.3 s more, then let go)
    if (acted && which === 'launch') vz = Math.max(vz, s.VZ4);
    if (settled(k)) break;
    await t.p.waitForTimeout(50);
  }
  bctl.stop = true;
  await clicked;
  ctl.stop = true;
  if (walk) await walk;
  if (acted) await acted;
  await t.b.close();
  const gt = log.map(q => Math.round(q.GT)), gi = log.map(q => Math.round(q.GI));
  const end = log[log.length - 1];
  const dist = Math.hypot(end.X4 - end.X0, end.Y4 - end.Y0, end.Z4 - end.Z0);
  // (seen through A: a sample with GT 1, or the box jumping between two samples: a teleport can take less than one)
  const jumped = log.some((q, k) => k && Math.hypot(q.X4 - log[k - 1].X4, q.Z4 - log[k - 1].Z4) > 300);
  const sawThrough = gt.includes(1) || jumped, back = gt[gt.length - 1] === 0, held = gi.indexOf(5) >= 0 && gi.slice(gi.indexOf(5)).every(v => v === 5);
  // back: the walk's latch lets go ~0.25 s after the key-up; on a slow page the player may follow the box through A,
  // which makes the run say nothing about backing off: run it again
  if (which === 'back' && log.some(q => q.Z0 < -400)) { console.log('back: the player overshot into A; again'); return 'again'; }
  if (which === 'launch') {
    const ok = sawThrough && Math.round(end.GI) === 0 && Math.round(end.GT) === 0 && vz > 600;
    V.ok('launch', ok, `seen through A ${sawThrough}, let go ${Math.round(end.GI) === 0}, GT ${r1(end.GT)}, fastest +z after the click ${r1(vz)} (out of B into the room)`);
    return ok;
  }
  const side = which !== 'back' || (end.X0 > -560 && end.X4 > -560 && Math.abs(end.Z4 - 40) < 120);
  const ok = sawThrough && back && held && dist < 260 && side;
  V.ok(which, ok, `held all along ${held}, seen through A ${sawThrough}, back on the player's side ${back}, box ${r1(dist)} from the player at the end${which === 'back' ? `, both on A's side ${side}` : ''}`);
  return ok;
}
(async () => {
  const [src, which = 'all'] = process.argv.slice(2);
  for (const w of ['carry', 'reach', 'back', 'launch'])
    if (which === 'all' || which === w) {
      let r;
      for (let k = 0; k < 3 && (r === undefined || r === 'again'); k++) r = await scenario(src, w, w === 'reach' ? [260, -470] : [-400, 40]);
      if (r === 'again') V.ok(w, false, 'the player overshot into A three times');
    }
  V.done();
})().catch(V.crash);
