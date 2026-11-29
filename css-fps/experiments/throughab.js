// throughab.js: the smoke test's "through" check alone, per variant (page or page+extra.css), N rounds interleaved
const fs = require('fs');
const L = require('../tools/lib.js');
(async () => {
  const [n, ...vs] = process.argv.slice(2);
  const res = vs.map(() => []);
  for (let r = 0; r < +n; r++) for (let k = 0; k < vs.length; k++) {
    const [p, css] = vs[k].split('+'); let page = p;
    if (css) { page = 'out/_thr.html'; fs.writeFileSync(page, fs.readFileSync(p, 'utf8').replace('</head>', `<style>${fs.readFileSync(css, 'utf8')}</style></head>`)); }
    const t = await L.open(page); await t.p.waitForTimeout(1800);
    await L.press(t, '.gr .q1'); await t.p.waitForTimeout(200);
    const [x, y] = await L.aim(t, [0, 0, 180]); await L.click(t, x, y); await t.p.waitForTimeout(300);
    const a = await L.state(t.p, ['PAs', 'PAz', 'PBx', 'PBz']);
    const A = await L.arena(t); await t.p.mouse.move(A.cx, A.cy);
    const walk = L.hold(t, 'ArrowUp', 1500);
    let out = null, minz = 999; const t0 = Date.now();
    while (Date.now() - t0 < 3000 && !out) { const s = await L.state(t.p, ['X0', 'Z0']); minz = Math.min(minz, s.Z0); if (Math.abs(s.X0 - a.PBx) < 30 && s.Z0 < 0) out = s; await t.p.waitForTimeout(30); }
    await walk;
    res[k].push(out ? `out@${Date.now() - t0}` : `no(z${minz.toFixed(0)})`);
    await t.b.close();
  }
  vs.forEach((v, k) => console.log(v.padEnd(36), res[k].join(' ')));
})();
