// cropbox.js page.html [poses] [seed]: the eye's windows cut to the screen (gen.py: the box around the corners' hits,
// and at a slant the lines where the view's sides meet the plane), checked against brute force: random camera poses
// (pinned on .cam as experiments/pose.js does) by portal A (a wall portal near a corner) and B (on the floor); for each,
// the portal's points inside the view's frustum (the corner rays the page computes, --wq<c>) on a half-unit grid, whose
// box must lie inside the page's (--wx0..--wy1), and must not be culled (--wof). Prints the misses (none is the pass),
// how often the window stayed whole when under 60% of it was on screen, and the box's tightness (seen area / box area).
// DBG=1 prints the whole ones' values. Harness only.
const L = require('../tools/lib.js');
const INI = {iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 1, iPBx: 0, iPBy: 0, iPBz: 0, ix0: 300, iz0: 300};
(async () => {
  const [page, N = 300, seed0 = 1] = process.argv.slice(2);
  const t = await L.openAt(page, INI, {page: {viewport: {width: 1280, height: 720}}});
  const A = await L.arena(t); await t.p.mouse.move(A.cx, A.cy);
  await t.p.waitForTimeout(1500);
  const EYE = +(t.info.consts.EYE || 50);
  let seed = +seed0; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  await t.p.evaluate(() => { const s = document.createElement('style'); s.id = 'pose'; document.head.append(s); });
  let bad = 0, tight = [], whole = 0, n = 0;
  for (let k = 0; k < +N; k++) {
    const P = k % 2 ? 'A' : 'B';
    // eye: A (back wall, z -560, x 480, y -80 centre), B (floor at origin)
    let ex, ey, ez;
    if (P === 'A') { ex = 480 + (rnd() - 0.5) * 300; ez = -560 + 2 + rnd() ** 2 * 200; ey = -72 + (rnd() - 0.5) * 40; }
    else { ex = (rnd() - 0.5) * 300; ez = (rnd() - 0.5) * 300; ey = -72 - rnd() * 100; }
    const yaw = rnd() * 2 * Math.PI, pitch = (rnd() - 0.5) * 1.2, roll = (rnd() - 0.5) * 0.3;
    await t.p.evaluate(c => { document.getElementById('pose').textContent = c; },
      `.cam{--cox:0 !important;--coy:0 !important;--coz:0 !important;--yp:0 !important;--exr:${ex} !important;--eyc:${ey + EYE} !important;--ezr:${ez} !important;--yo:${yaw} !important;--cpt:${pitch} !important;--crr:${roll} !important}.look{--cpt:${pitch} !important;--crr:${roll} !important}`);
    await t.p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
    const v = await t.p.evaluate(P => {
      const w = getComputedStyle(document.querySelector(`.cam>.p${P}>.win`)), c = getComputedStyle(document.querySelector('.cam'));
      const g = (s, n) => +s.getPropertyValue('--' + n);
      const o = {}; for (const n of ['wx0', 'wx1', 'wy0', 'wy1', 'xt', 'xb', 'xn', 'wof', 'K', 'wany', 'wot', 'wob', 'wdt', 'wdb', ...[0,1,2,3].flatMap(e => ['m','dt','db','ht','hb','ct','cb'].map(x => `e${e}${x}`)), ...[0,1,2,3].flatMap(c => ['h','t','b'].map(x => `wq${c}${x}`))]) o[n] = g(w, n);
      o.q = [0, 1, 2, 3].map(i => ['x', 'y', 'z'].map(a => g(w, `wq${i}${a}`)));
      if (o.q.some(q => !q.some(Boolean))) throw new Error('no corner rays: --wq<c> renamed?');
      o.e = ['ex', 'ey', 'ez'].map(n => g(c, n));
      o.T = ['x', 'y', 'z'].map(a => g(w, `${P}t${a}`)); o.B = ['x', 'y', 'z'].map(a => g(w, `${P}b${a}`)); o.Nn = ['x', 'y', 'z'].map(a => g(w, `${P}n${a}`));
      o.C = ['x', 'y', 'z'].map(a => g(w, `c${P}${a}`));
      return o; }, P);
    if (v.xn < 1) continue;
    const cr = (u, w) => [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
    const dot = (u, w) => u[0] * w[0] + u[1] * w[1] + u[2] * w[2];
    const sides = [[0, 2], [3, 1], [1, 0], [2, 3]].map(([a, b]) => cr(v.q[a], v.q[b]));
    // orientation: the view's centre ray must be inside each side's half-space
    const mid = [0, 1, 2].map(i => v.q.reduce((s, q) => s + q[i], 0));
    const sg = sides.map(s => Math.sign(dot(s, mid)));
    let t0 = 1e9, t1 = -1e9, b0 = 1e9, b1 = -1e9;
    const PW = 50, PH = 80;
    for (let ti = 0; ti <= 200; ti++) for (let bi = 0; bi <= 320; bi++) {
      const tt = -PW + ti * 0.5, bb = -PH + bi * 0.5;
      if ((tt / PW) ** 2 + (bb / PH) ** 2 > 1) continue;        // the ellipse
      const p = [0, 1, 2].map(i => v.C[i] + tt * v.T[i] + bb * v.B[i] - v.e[i]);
      if (sides.every((s, i) => dot(s, p) * sg[i] >= 0)) { t0 = Math.min(t0, tt); t1 = Math.max(t1, tt); b0 = Math.min(b0, bb); b1 = Math.max(b1, bb); }
    }
    if (t0 > t1) continue;    // nothing on screen
    n++;
    if (v.wof === 1) { if ((t1 - t0) * (b1 - b0) > 4) { bad++; console.log('CULLED', P, `eye ${v.e.map(x => x.toFixed(0))} yaw ${yaw.toFixed(2)} pitch ${pitch.toFixed(2)} true t[${t0},${t1}] b[${b0},${b1}] page t[${v.wx0},${v.wx1}] b[${v.wy0},${v.wy1}]`); } continue; }
    // (the page's box is in t, b of the window; the window's x is t and y is b: check the sign convention once)
    const ok = v.wx0 <= t0 + 0.01 && v.wx1 >= t1 - 0.01 && v.wy0 <= b0 + 0.01 && v.wy1 >= b1 - 0.01;
    const area = (v.wx1 - v.wx0) * (v.wy1 - v.wy0), need = (t1 - t0) * (b1 - b0);
    if (v.wx1 - v.wx0 >= 99 && v.wy1 - v.wy0 >= 159 && need < 0.6 * 16000) { whole++; if (process.env.DBG && whole <= 6) console.log('WHOLE', P, `true t[${t0},${t1}] b[${b0},${b1}]`, JSON.stringify(Object.fromEntries(Object.entries(v).filter(([k]) => /^(e\d|wq\d[htb]|wo|wd)/.test(k)).map(([k, x]) => [k, +(+x).toPrecision(4)])))); }
    tight.push(need / Math.max(1, area));
    if (!ok) { bad++; if (bad <= 12) console.log('MISS', P, `eye ${v.e.map(x => x.toFixed(0))} yaw ${yaw.toFixed(2)} pitch ${pitch.toFixed(2)} roll ${roll.toFixed(2)} hits ${v.q.map(q => Math.sign(dot(q, v.Nn))).join('')}`,
      `page t[${v.wx0},${v.wx1}] b[${v.wy0},${v.wy1}] true t[${t0},${t1}] b[${b0},${b1}] xn ${v.xn.toFixed(1)}`); }
  }
  tight.sort((a, b) => a - b);
  console.log(`${n} poses with the portal on screen: ${bad} boxes missing visible parts, ${whole} whole needlessly; need/area median ${tight[tight.length >> 1].toFixed(2)}, p10 ${tight[Math.floor(tight.length * 0.1)].toFixed(2)}`);
  await t.b.close();
  if (bad || !n) process.exitCode = 1;
})();
