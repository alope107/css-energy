// viewsteps.js page.html ... [walk,wall,fall,turn,portal,loop,hold,holdturn,tumble]: how evenly the drawn view moves from frame to
// frame. The page's clock (#LT's clk) is paused and moved by one refresh period per animation frame (HZ=60,120), so load
// changes nothing; each frame reads what is drawn: .cam's eye and yaw, .look's pitch, a held body's place. Per scene:
//   still     frames on which the view didn't move, of those between its first and last move at speed
//   uneven    the largest change of its move from one frame to the next, px (turns: degrees), over the frame's own move
//             left out: a scene's start, stop and landing change it for good reason, so the median is printed too
//   back      the furthest it went back against its way, px (a snap back)
//   tumble    a block thrown up spinning (6 rad/s): how far it is turned from one frame to the next, degrees, in the air
//   held      hold, holdturn: the held body on the screen: its largest move from a frame to the next, view px
// VERBOSE=1: every frame. Harness only.
const L = require('../tools/lib.js');
const args = process.argv.slice(2), pages = args.filter(a => a.endsWith('.html'));
const ONLY = (args.find(a => !a.endsWith('.html')) || 'walk,wall,fall,turn,portal,loop,hold,holdturn,tumble').split(',');
const r2 = v => Math.round(v * 100) / 100, HZ = (process.env.HZ || '60,120').split(',').map(Number);
const FLOOR = {iPAs: 1, iPAx: 100, iPAy: 0, iPAz: 300, iPBs: 2, iPBx: 100, iPBy: -440, iPBz: 300};     // (floor and ceiling, one over the other)
const SC = {
  walk: {ini: {ix0: 450, iz0: 450}, key: 'ArrowUp', s: 1.6},
  wall: {ini: {ix0: -300, iz0: 300, iYT: Math.PI}, key: 'ArrowUp', s: 2},
  fall: {ini: {ix0: 450, iy0: -400, iz0: 450}, s: 1.1, reset: true},
  turn: {ini: {ix0: 100, iz0: 300}, zone: true, s: 1},
  portal: {ini: {...L.TWO, ix0: -330, iz0: 40, iYT: 1.5 * Math.PI}, key: 'ArrowUp', s: 1.8},
  loop: {ini: {...FLOOR, ix0: 100, iy0: -200, iz0: 300}, s: 1.6, reset: true},
  hold: {held: true, ini: {ix0: 450, iz0: 480, ix4: 450, iz4: 330}, key: 'ArrowUp', s: 2},
  holdturn: {held: true, ini: {ix0: 100, iz0: 330, ix4: 100, iz4: 200}, zone: true, s: 1.6},
  tumble: {ini: {ix0: 450, iz0: 480, ix4: 450, iy4: -150, iz4: 200, ivy4: -500, iwx4: 5, iwy4: 1, iwz4: 3, isc4: 0}, s: 0.9, reset: true, spin: true},
};
(async () => {
  for (const page of pages) for (const hz of HZ) for (const nm of ONLY) {
    const sc = SC[nm], t = await L.openAt(page, sc.ini, {viewport: {width: 960, height: 540}});
    // (settled first: in the page's first second, the clock paused, passes counted time twice; the falls start by reset)
    await t.p.waitForTimeout(1500);
    if (sc.held) { await L.click(t, ...await L.aim(t, [sc.ini.ix4, -18, sc.ini.iz4])); await L.waitPhys(t, 1.5); }
    const A = await L.arena(t), c = t.info.consts, ctl = {};
    let walk = null;
    if (sc.key) walk = L.hold(t, sc.key, 60000, {ctl, delay: 0, rate: 10});     // (10 repeats a second: they come in wall time, the clock by frames, and at 30
    // a loaded machine once in ~15 runs moved the scroll past half its period in a pass: the latch turned the walk round)
    if (sc.zone) await t.p.mouse.move(A.cx + (c.VW / 2 - c.ZX / 1.6) * A.u, A.cy);
    const rows = await t.p.evaluate(([hz, n, b, reset]) => new Promise(res => {
      const clk = document.getElementById('LT').getAnimations().find(a => a.animationName === 'clk'); clk.pause();
      const cam = getComputedStyle(document.querySelector('.cam')), look = getComputedStyle(document.querySelector('.look'));
      const w = getComputedStyle(document.querySelector('.cam>.bodies>.w' + b)), g = (s, k) => +s.getPropertyValue('--' + k);
      const LS = getComputedStyle(document.getElementById('LS'));
      // (the rotation drawn: `rotate` (axis, angle), then the pose's matrix)
      const bd = getComputedStyle(document.querySelector('.cam>.bodies>.w' + b + '>.bd'));
      const rot = () => { const v = bd.rotate.match(/-?[\d.]+(e-?\d+)?/g), m = new DOMMatrix(bd.transform), q = new DOMMatrix(), u = (v || []).map(Number);
        if (u.length === 4 && Math.hypot(u[0], u[1], u[2]) > 1e-9) q.rotateAxisAngleSelf(u[0], u[1], u[2], u[3]); else if (u.length === 1) q.rotateAxisAngleSelf(0, 0, 1, u[0]);
        const d = q.multiply(m); return [d.m11, d.m12, d.m13, d.m21, d.m22, d.m23, d.m31, d.m32, d.m33]; };
      const t0 = clk.currentTime, out = [], app = document.getElementById('app'); let k = 0; if (reset) app.style.setProperty('--rst', 1);
      const f = () => { if (k === 4) app.style.removeProperty('--rst'); out.push([g(cam, 'ex'), g(cam, 'ey'), g(cam, 'ez'), g(cam, 'vyt'), g(look, 'cpt'), g(w, 'Rx'), g(w, 'Ry'), g(w, 'Rz'), g(look, 'crr'), g(LS, 'X0'), rot()]);
        if (++k > n) return res(out); clk.currentTime = t0 + k * 1000 / hz; requestAnimationFrame(f); };
      requestAnimationFrame(f); }), [hz, Math.round(sc.s * hz), 4, !!sc.reset]);
    ctl.stop = true; if (walk) await walk;
    await t.b.close();
    if (process.env.VERBOSE) rows.forEach((r, k) => console.log(k, r.map(r2).join(' ')));
    if (sc.spin) {     // (from the first turn to the last before it lands: 0.15 s to 0.8 s)
      const a = rows.slice(1).map((r, k) => Math.acos(Math.max(-1, Math.min(1, (r[10].reduce((x, v, j) => x + v * rows[k][10][j], 0) - 1) / 2))) * 180 / Math.PI).slice(Math.round(0.15 * hz), Math.round(0.8 * hz));
      const e = a.slice(1).map((v, k) => Math.abs(v - a[k])).sort((x, y) => x - y);
      if (process.env.VERBOSE) console.log(a.map(r2).join(' '));
      console.log(`${page} ${hz} Hz tumble   most ${r2(Math.max(...a))} deg/frame; still ${a.filter(v => v < 0.05).length} of ${a.length}; uneven: median ${r2(e[e.length >> 1])}, 90% ${r2(e[Math.floor(e.length * 0.9)])}, most ${r2(e[e.length - 1])} deg`);
      continue;
    }
    const turnS = nm === 'turn' || nm === 'holdturn';
    const mv = rows.slice(1).map((r, k) => turnS ? [(((r[3] - rows[k][3]) * 180 / Math.PI + 540) % 360) - 180, 0, 0] : [0, 1, 2].map(j => r[j] - rows[k][j]));
    const len = mv.map(v => Math.hypot(...v)), cross = len.map(l => !turnS && l > 120), top = Math.max(...len.filter((l, k) => !cross[k] && (!turnS || k > 5)));
    const on = len.map((l, k) => l > 0.35 * top ? k : -1).filter(k => k >= 0), a = on[0], z = on[on.length - 1];
    let still = 0, unev = [], back = 0, near = 0;
    for (let k = a; k <= z; k++) { if (cross[k]) { near = 2; continue; } if (len[k] < 0.02 * top) still++; }
    for (let k = a + 1; k <= z; k++) { if (cross[k] || cross[k - 1]) continue; unev.push(Math.hypot(...mv[k].map((v, j) => v - mv[k - 1][j])));
      const p = len[k - 1] || 1; back = Math.max(back, -mv[k].reduce((s, v, j) => s + v * mv[k - 1][j], 0) / p); }
    unev.sort((x, y) => x - y);
    // the held body on the screen: the transform of .cam and .look
    let held = '';
    if (sc.held) { const scr = rows.map(r => { const d = [r[5] - r[0], r[6] - r[1], r[7] - r[2]], cy = Math.cos(r[3]), sy = Math.sin(r[3]), cp = Math.cos(r[4]), sp = Math.sin(r[4]);
        const x = d[0] * cy + d[2] * sy, z1 = -d[0] * sy + d[2] * cy, y = d[1] * cp - z1 * sp, zz = d[1] * sp + z1 * cp; return [x * c.PERSP / -zz, y * c.PERSP / -zz]; });
      const h = scr.slice(1).map((q, k) => Math.hypot(q[0] - scr[k][0], q[1] - scr[k][1])).slice(Math.round(hz * 0.6)); h.sort((x, y) => x - y);
      held = `; held body on the screen, from frame to frame: median ${r2(h[h.length >> 1])}, most ${r2(h[h.length - 1])} px`; }
    const u = turnS ? ' deg' : ' px';
    console.log(`${page} ${hz} Hz ${nm.padEnd(8)} fastest ${r2(top)}${u}/frame; still ${still} of ${z - a + 1}; uneven: median ${r2(unev[unev.length >> 1])}, 90% ${r2(unev[Math.floor(unev.length * 0.9)])}, most ${r2(unev[unev.length - 1])}${u}; back ${r2(back)}${u}` +
                `${cross.some(Boolean) ? `; ${cross.filter(Boolean).length} crossings` : ''}${held}`);
  }
  process.exit(0);
})().catch(e => { console.error(e); process.exit(2); });
