// rAF fps while the mouse sweeps (one move per frame, as a real mouse's are coalesced), idle page (harness only)
const L = require('../tools/lib.js');
(async () => {
  const t = await L.open(process.argv[2]);
  await t.p.waitForTimeout(5000);
  const A = await L.arena(t);
  const fps = t.p.evaluate(() => new Promise(r => { let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 < 2000) requestAnimationFrame(f); else r(n / 2); }; requestAnimationFrame(f); }));
  const t0 = Date.now(); let k = 0;
  while (Date.now() - t0 < 2000) { await t.p.mouse.move(A.cx + 300 * Math.sin(k / 12) * A.u, A.cy + 100 * Math.cos(k / 17) * A.u); k++; await t.p.waitForTimeout(16); }
  console.log('rAF fps during a mouse sweep', await fps, 'moves', k);
  await t.b.close();
})();
